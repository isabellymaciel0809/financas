"""Acerto da categorização em produção, medido pelas correções do próprio usuário.

A avaliação offline (evals/) mede o acerto num conjunto rotulado. Aqui a medida vem do uso: cada
transação guarda a primeira sugestão automática (`suggested_*`), e uma sugestão conta como erro
quando a categoria atual é outra. Depois da importação, a categoria só muda por ação da pessoa:
correção, categoria apagada ou correção de outra transação do mesmo estabelecimento.

É um teto, não o acerto exato: o que a pessoa nunca conferiu conta como certo. Por isso o
resultado separa as sugestões da LLM com confiança baixa, que o app manda revisar (filtro "Só o
que precisa de revisão" das transações): nelas, a pessoa olhou de verdade.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CategorizedBy, Transaction

REVIEW_THRESHOLD = 0.6  # abaixo disso, a sugestão da LLM precisa de revisão
STAGES = (CategorizedBy.rule, CategorizedBy.llm, CategorizedBy.memory)


@dataclass
class Tally:
    suggested: int = 0
    corrected: int = 0

    def add(self, corrected: bool) -> None:
        self.suggested += 1
        self.corrected += corrected

    @property
    def accuracy(self) -> float | None:
        if not self.suggested:
            return None
        return 1 - self.corrected / self.suggested


@dataclass
class Accuracy:
    since: date | None = None  # data da primeira sugestão medida
    total: Tally = field(default_factory=Tally)
    by_stage: dict[str, Tally] = field(default_factory=lambda: {s.value: Tally() for s in STAGES})
    llm_low_confidence: Tally = field(default_factory=Tally)


def production_accuracy(db: Session) -> Accuracy:
    rows = db.execute(
        select(
            Transaction.suggested_by,
            Transaction.suggested_confidence,
            Transaction.suggested_category_id,
            Transaction.category_id,
            Transaction.created_at,
        ).where(Transaction.suggested_by.is_not(None))
    ).all()

    result = Accuracy()
    for stage, confidence, suggested, current, created_at in rows:
        corrected = current != suggested
        result.total.add(corrected)
        result.by_stage.setdefault(stage, Tally()).add(corrected)
        if stage == CategorizedBy.llm and confidence is not None and confidence < REVIEW_THRESHOLD:
            result.llm_low_confidence.add(corrected)
        if created_at is not None:
            day = created_at.date()
            result.since = day if result.since is None else min(result.since, day)
    return result
