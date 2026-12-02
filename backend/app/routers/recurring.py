from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Category, RecurringDismissal
from app.routers.dashboard import month_range
from app.schemas import CategoryOut, RecurringDismissIn, RecurringItem, RecurringSummary
from app.services.recurring import detect_recurring

router = APIRouter(prefix="/recurring", tags=["assinaturas"])


def display_name(description: str) -> str:
    """O estabelecimento sem o prefixo do banco.

    "Compra no débito - NETFLIX.COM" -> "NETFLIX.COM".
    """
    _, sep, name = description.partition(" - ")
    return name.strip() if sep and name.strip() else description


@router.get("", response_model=RecurringSummary)
def recurring(db: Session = Depends(get_db)):
    """Assinaturas e contas fixas do extrato, com reajustes e cobranças que não vieram."""
    reference, found = detect_recurring(db)
    dismissed = set(db.scalars(select(RecurringDismissal.merchant_key)))
    categories = {c.id: c for c in db.scalars(select(Category))}

    items = [
        RecurringItem(
            merchant_key=r.merchant_key,
            name=display_name(r.description),
            description=r.description,
            category=(
                CategoryOut.model_validate(categories[r.category_id])
                if r.category_id in categories
                else None
            ),
            fixed=r.fixed,
            amount_cents=r.amount_cents,
            charges=r.charges,
            last_date=r.last_date,
            next_date=r.next_date,
            late=r.late,
            days_late=max(0, r.days_late),
            previous_cents=r.previous_cents,
            dismissed=r.merchant_key in dismissed,
        )
        for r in found
    ]
    active = [i for i in items if not i.dismissed]

    upcoming = 0
    if reference is not None:
        _, month_end = month_range(reference.strftime("%Y-%m"))
        upcoming = sum(i.amount_cents for i in active if reference < i.next_date < month_end)

    return RecurringSummary(
        reference_date=reference,
        monthly_total_cents=sum(i.amount_cents for i in active),
        upcoming_this_month_cents=upcoming,
        items=items,
    )


@router.post("/dismissals", status_code=204)
def dismiss(body: RecurringDismissIn, db: Session = Depends(get_db)):
    """Marca como "não é assinatura": sai do total mensal (pode ser desfeito)."""
    exists = db.scalar(
        select(RecurringDismissal.id).where(RecurringDismissal.merchant_key == body.merchant_key)
    )
    if exists is None:
        db.add(RecurringDismissal(merchant_key=body.merchant_key))
        db.commit()
    return Response(status_code=204)


@router.delete("/dismissals/{merchant_key}", status_code=204)
def undo_dismiss(merchant_key: str, db: Session = Depends(get_db)):
    db.execute(delete(RecurringDismissal).where(RecurringDismissal.merchant_key == merchant_key))
    db.commit()
    return Response(status_code=204)
