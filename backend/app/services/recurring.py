"""Assinaturas e contas fixas encontradas no extrato (Netflix, aluguel, luz...), sem LLM.

Um estabelecimento (`merchant_key`) é recorrente quando cobra uma vez por mês, com intervalo
regular e valor parecido. É uma regra fixa pelo mesmo motivo dos alertas de gasto (insights.py):
o valor precisa estar certo e a regra precisa ser fácil de explicar.

A regra, em ordem:

1. Do último pagamento para trás, pega a sequência de cobranças com 25 a 35 dias entre uma e
   outra. Duas cobranças a menos de 25 dias (Uber, iFood) quebram a sequência: não é mensal.
2. Dessa sequência, fica o trecho final em que os valores são parecidos (até 25% da mediana).
   A última cobrança pode ir até o dobro ou cair à metade, para não perder um reajuste.
3. Valor fixo (até 2% ou R$ 0,10 de diferença) em no máximo dois patamares, o antigo e o atual,
   é uma assinatura; senão, é uma conta de valor variável, como a luz. Se o patamar mudou na
   última cobrança, aparece o reajuste ("Netflix: de R$ 39,90 para R$ 44,90").
4. São precisas 3 cobranças, ou 2 de valor idêntico ao centavo (assinatura recém-assinada; dois
   valores iguais por acaso, um mês depois, são raros). Conta de valor variável precisa de 4:
   três gastos parecidos, um por mês, ainda podem ser coincidência.

A data de referência é a da última transação do extrato, não a de hoje: quem importou o
extrato até o dia 12 não tem as cobranças do dia 15 "atrasadas".

Limitações conhecidas: duas assinaturas com a mesma chave de estabelecimento (YouTube Premium e
Google One, ambos "google") se quebram uma à outra; assinaturas anuais não são detectadas.
"""

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Transaction

LOOKBACK_DAYS = 400  # pouco mais de um ano de extrato
MIN_GAP_DAYS, MAX_GAP_DAYS = 25, 35  # uma cobrança por mês, com folga para fim de semana
SIMILAR = 0.25  # numa conta de valor variável, cada cobrança a até 25% da mediana
MAX_JUMP = 2.0  # a última cobrança pode ir até o dobro (ou cair à metade): reajuste
MIN_CHARGES = 3  # ou 2, se o valor for idêntico ao centavo
MIN_CHARGES_VARIABLE = 4  # valor variável é sinal fraco: precisa de mais meses
LATE_AFTER_DAYS = 5  # passou do dia previsto mais isso: "ainda não foi cobrada"
ENDED_AFTER_DAYS = 35  # passou mais de um mês do previsto: encerrada, sai da lista


@dataclass(frozen=True)
class Charge:
    date: date
    cents: int  # positivo: quanto saiu
    description: str
    category_id: int | None


@dataclass(frozen=True)
class Recurring:
    merchant_key: str
    description: str  # da última cobrança
    category_id: int | None
    fixed: bool  # valor fixo (assinatura) ou variável (conta de consumo)
    amount_cents: int  # quanto pesa por mês: a última cobrança, ou a mediana se o valor varia
    charges: int  # cobranças na sequência
    last_date: date
    next_date: date
    days_late: int  # positivo: dias desde a data prevista sem a cobrança aparecer
    previous_cents: int | None  # valor antes do reajuste da última cobrança

    @property
    def late(self) -> bool:
        return self.days_late > LATE_AFTER_DAYS

    @property
    def needs_attention(self) -> bool:
        return self.late or self.previous_cents is not None


def same_value(a: int, b: int) -> bool:
    """Mesmo valor de assinatura: até 2% ou R$ 0,10 de diferença (arredondamento, IOF...)."""
    return abs(a - b) <= max(10, round(0.02 * max(a, b)))


def _monthly_run(charges: list[Charge]) -> list[Charge]:
    """A sequência mais recente de cobranças com um mês (25 a 35 dias) entre cada uma."""
    run = [charges[-1]]
    for charge in reversed(charges[:-1]):
        if not MIN_GAP_DAYS <= (run[0].date - charge.date).days <= MAX_GAP_DAYS:
            break
        run.insert(0, charge)
    return run


def _similar_tail(charges: list[Charge]) -> list[Charge]:
    """O trecho final mais longo em que todos os valores estão perto da mediana do trecho."""
    for start in range(len(charges)):
        tail = charges[start:]
        mid = median(c.cents for c in tail)
        if all(abs(c.cents - mid) <= SIMILAR * mid for c in tail):
            return tail
    return charges[-1:]


def _fixed_value(run: list[Charge]) -> tuple[bool, int | None]:
    """Valor fixo é no máximo dois patamares: o antigo e o atual (39,90, 39,90, 44,90, 44,90).

    Devolve se o valor é fixo e, se o reajuste veio na última cobrança, o valor de antes. O
    aviso de reajuste aparece uma vez: na cobrança seguinte, o valor novo já é o normal.
    """
    current = run[-1].cents
    split = len(run)
    while split > 0 and same_value(run[split - 1].cents, current):
        split -= 1
    before = run[:split]
    if not all(same_value(c.cents, before[-1].cents) for c in before):
        return False, None
    if split == len(run) - 1 and len(before) >= 2:
        return True, before[-1].cents
    return True, None


def _next_charge(last: date, day: int) -> date:
    """O dia de cobrança no mês seguinte ao último pagamento (dia 31 vira o último do mês)."""
    year, month = last.year + last.month // 12, last.month % 12 + 1
    return date(year, month, min(day, monthrange(year, month)[1]))


def detect_series(key: str, charges: list[Charge], reference: date) -> Recurring | None:
    """Decide se as cobranças (em ordem de data) de um estabelecimento são recorrentes."""
    run = _monthly_run(charges)
    if len(run) < 2:
        return None
    *body, last = run
    body = _similar_tail(body)
    base = median(c.cents for c in body)
    if not base / MAX_JUMP <= last.cents <= base * MAX_JUMP:
        return None

    run = [*body, last]
    if len(run) < MIN_CHARGES and not (len(run) == 2 and run[0].cents == run[1].cents):
        return None

    fixed, previous_cents = _fixed_value(run)
    if not fixed and len(run) < MIN_CHARGES_VARIABLE:
        return None
    next_date = _next_charge(last.date, round(median(c.date.day for c in run)))
    days_late = (reference - next_date).days
    if days_late > ENDED_AFTER_DAYS:
        return None

    return Recurring(
        merchant_key=key,
        description=last.description,
        category_id=last.category_id,
        fixed=fixed,
        amount_cents=last.cents if fixed else round(median(c.cents for c in run[-3:])),
        charges=len(run),
        last_date=last.date,
        next_date=next_date,
        days_late=days_late,
        previous_cents=previous_cents,
    )


def detect_recurring(db: Session) -> tuple[date | None, list[Recurring]]:
    """Assinaturas e contas fixas ativas, com a data de referência (última transação).

    Primeiro as que pedem atenção (reajuste ou cobrança que não veio), depois as mais caras.
    """
    reference = db.scalar(select(func.max(Transaction.date)))
    if reference is None:
        return None, []

    rows = db.execute(
        select(
            Transaction.merchant_key,
            Transaction.date,
            Transaction.amount_cents,
            Transaction.description,
            Transaction.category_id,
        )
        .where(
            Transaction.date >= reference - timedelta(days=LOOKBACK_DAYS),
            Transaction.amount_cents < 0,
        )
        .order_by(Transaction.date, Transaction.id)
    ).all()

    by_merchant: dict[str, list[Charge]] = defaultdict(list)
    for key, tx_date, amount, description, category_id in rows:
        by_merchant[key].append(Charge(tx_date, -amount, description, category_id))

    found = [
        series
        for key, charges in by_merchant.items()
        if (series := detect_series(key, charges, reference)) is not None
    ]
    found.sort(key=lambda r: (not r.needs_attention, -r.amount_cents))
    return reference, found
