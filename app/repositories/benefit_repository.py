"""MOJE POGODNOSTI - upiti nad PULS_POGODNOST* tabelama (bez ORM relationship-a)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.pogodnost import Pogodnost, PogodnostKategorija, PogodnostPartner


class BenefitRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, obj):
        self.db.add(obj)
        self.db.flush()
        return obj

    # ============================================================= pogodnosti
    def list_benefits(self, aktivna: str | None = None) -> list[Pogodnost]:
        stmt = select(Pogodnost)
        if aktivna is not None:
            stmt = stmt.where(Pogodnost.aktivna == aktivna)
        stmt = stmt.order_by(Pogodnost.redosled, Pogodnost.id)
        return list(self.db.execute(stmt).scalars().all())

    def get_benefit(self, benefit_id: int) -> Pogodnost | None:
        stmt = select(Pogodnost).where(Pogodnost.id == benefit_id)
        return self.db.execute(stmt).scalars().first()

    def get_benefit_for_update(self, benefit_id: int) -> Pogodnost | None:
        stmt = select(Pogodnost).where(Pogodnost.id == benefit_id).with_for_update()
        return self.db.execute(stmt).scalars().first()

    def active_partner_counts(self, benefit_ids: list[int]) -> dict[int, int]:
        """Broj aktivnih partnera u aktivnim kategorijama, po pogodnosti."""
        if not benefit_ids:
            return {}
        stmt = (
            select(PogodnostPartner.pogodnost_id, func.count(PogodnostPartner.id))
            .join(PogodnostKategorija, PogodnostKategorija.id == PogodnostPartner.kategorija_id)
            .where(
                PogodnostPartner.pogodnost_id.in_(sorted(benefit_ids)),
                PogodnostPartner.aktivan == "D",
                PogodnostKategorija.aktivna == "D",
            )
            .group_by(PogodnostPartner.pogodnost_id)
        )
        return {int(pid): int(n) for pid, n in self.db.execute(stmt).all()}

    # ============================================================= kategorije
    def list_categories(self, aktivna: str | None = None) -> list[PogodnostKategorija]:
        stmt = select(PogodnostKategorija)
        if aktivna is not None:
            stmt = stmt.where(PogodnostKategorija.aktivna == aktivna)
        stmt = stmt.order_by(PogodnostKategorija.redosled, PogodnostKategorija.naziv)
        return list(self.db.execute(stmt).scalars().all())

    def get_category(self, kategorija_id: int) -> PogodnostKategorija | None:
        stmt = select(PogodnostKategorija).where(PogodnostKategorija.id == kategorija_id)
        return self.db.execute(stmt).scalars().first()

    def get_category_for_update(self, kategorija_id: int) -> PogodnostKategorija | None:
        stmt = select(PogodnostKategorija).where(PogodnostKategorija.id == kategorija_id).with_for_update()
        return self.db.execute(stmt).scalars().first()

    def category_by_name(self, naziv: str) -> PogodnostKategorija | None:
        stmt = select(PogodnostKategorija).where(func.upper(PogodnostKategorija.naziv) == naziv.upper())
        return self.db.execute(stmt).scalars().first()

    # =============================================================== partneri
    def list_partners(self, benefit_id: int, aktivan: str | None = None) -> list[PogodnostPartner]:
        stmt = select(PogodnostPartner).where(PogodnostPartner.pogodnost_id == benefit_id)
        if aktivan is not None:
            stmt = stmt.where(PogodnostPartner.aktivan == aktivan)
        stmt = stmt.order_by(PogodnostPartner.redosled, PogodnostPartner.naziv, PogodnostPartner.id)
        return list(self.db.execute(stmt).scalars().all())

    def get_partner_for_update(self, partner_id: int) -> PogodnostPartner | None:
        stmt = select(PogodnostPartner).where(PogodnostPartner.id == partner_id).with_for_update()
        return self.db.execute(stmt).scalars().first()
