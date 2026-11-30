"""Mesecne RANG LISTE i DOSTIGNUCA - upiti nad PULS_RANG_*, PULS_DOSTIGNUCA i rezultatima igre/kviza."""

import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.iis_orgjed import IisOrgjed
from app.models.igra import REZULTAT_RESEN, IgraRezultat
from app.models.korisnik import Korisnik
from app.models.korisnik_raspored import KorisnikRaspored
from app.models.kviz import POKUSAJ_ZAVRSEN, KvizPokusaj
from app.models.rang_lista import (
    MODUL_IGRA,
    Dostignuce,
    RangLista,
    RangListaKorisnik,
    RangNagrada,
)


class LeaderboardRepository:
    def __init__(self, db: Session):
        self.db = db

    # ================================================================ zbirovi
    def month_totals(self, modul: str, mesec: datetime.date) -> list[tuple[int, int, int, int, str | None]]:
        """[(korisnik_id, bodovi, broj_ucesca, ukupno_vreme_ms, orgjed_sifra)] za mesec."""
        if modul == MODUL_IGRA:
            t, status = IgraRezultat, REZULTAT_RESEN
        else:
            t, status = KvizPokusaj, POKUSAJ_ZAVRSEN
        stmt = (
            select(
                t.korisnik_id,
                func.sum(t.bodovi),
                func.count(),
                func.coalesce(func.sum(t.trajanje_ms), 0),
                func.max(t.orgjed_sifra),
            )
            .where(t.mesec == mesec, t.status == status)
            .group_by(t.korisnik_id)
        )
        return [
            (int(k), int(b or 0), int(c or 0), int(v or 0), o)
            for k, b, c, v, o in self.db.execute(stmt).all()
        ]

    # ============================================================ korisnici
    def users_by_ids(self, ids: set[int]) -> dict[int, Korisnik]:
        if not ids:
            return {}
        stmt = select(Korisnik).where(Korisnik.id.in_(sorted(ids)))
        return {int(k.id): k for k in self.db.execute(stmt).scalars().all()}

    def users_by_platni_broj(self, platni_broj: str) -> Korisnik | None:
        stmt = select(Korisnik).where(Korisnik.platni_broj == platni_broj)
        return self.db.execute(stmt).scalars().first()

    def primary_orgjed(self, korisnik_id: int) -> str | None:
        stmt = (
            select(KorisnikRaspored.orgjed_sifra)
            .where(KorisnikRaspored.korisnik_id == korisnik_id, KorisnikRaspored.aktivan == "D")
            .order_by(KorisnikRaspored.primarni, KorisnikRaspored.id)  # 'D' pre 'N'
            .limit(1)
        )
        return self.db.execute(stmt).scalars().first()

    def orgjed_names(self, sifre: set[str]) -> dict[str, str]:
        sifre = {s for s in sifre if s}
        if not sifre:
            return {}
        stmt = select(IisOrgjed.sifra, IisOrgjed.naziv).where(IisOrgjed.sifra.in_(sorted(sifre)))
        return {s: n for s, n in self.db.execute(stmt).all()}

    # ========================================================== podesavanja
    def settings_for(self, ids: set[int] | None = None) -> dict[int, RangListaKorisnik]:
        stmt = select(RangListaKorisnik)
        if ids is not None:
            if not ids:
                return {}
            stmt = stmt.where(RangListaKorisnik.korisnik_id.in_(sorted(ids)))
        return {int(s.korisnik_id): s for s in self.db.execute(stmt).scalars().all()}

    def excluded_ids(self) -> set[int]:
        stmt = select(RangListaKorisnik.korisnik_id).where(RangListaKorisnik.iskljucen == "D")
        return {int(k) for k in self.db.execute(stmt).scalars().all()}

    def get_setting(self, korisnik_id: int) -> RangListaKorisnik | None:
        return self.db.get(RangListaKorisnik, korisnik_id)

    def add_setting(self, s: RangListaKorisnik) -> RangListaKorisnik:
        self.db.add(s)
        self.db.flush()
        return s

    # =========================================================== zakljucano
    def locked_rows(self, modul: str, mesec: datetime.date) -> list[RangLista]:
        stmt = (
            select(RangLista)
            .where(RangLista.modul == modul, RangLista.mesec == mesec)
            .order_by(RangLista.pozicija_kompanija)
        )
        return list(self.db.execute(stmt).scalars().all())

    def is_locked(self, modul: str, mesec: datetime.date) -> bool:
        stmt = select(func.count()).where(RangLista.modul == modul, RangLista.mesec == mesec)
        return int(self.db.execute(stmt).scalar() or 0) > 0

    def add_locked(self, rows: list[RangLista]) -> None:
        self.db.add_all(rows)
        self.db.flush()

    # ============================================================== nagrade
    def prizes(self, modul: str, mesec: datetime.date) -> dict[int, RangNagrada]:
        stmt = select(RangNagrada).where(RangNagrada.modul == modul, RangNagrada.mesec == mesec)
        return {int(n.pozicija): n for n in self.db.execute(stmt).scalars().all()}

    def add_prize(self, n: RangNagrada) -> RangNagrada:
        self.db.add(n)
        self.db.flush()
        return n

    def delete_prize(self, n: RangNagrada) -> None:
        self.db.delete(n)
        self.db.flush()

    # =========================================================== dostignuca
    def get_achievement(self, korisnik_id: int, sifra: str, modul: str, mesec: datetime.date) -> Dostignuce | None:
        stmt = select(Dostignuce).where(
            Dostignuce.korisnik_id == korisnik_id,
            Dostignuce.sifra == sifra,
            Dostignuce.modul == modul,
            Dostignuce.mesec == mesec,
        )
        return self.db.execute(stmt).scalars().first()

    def get_achievement_by_id(self, dostignuce_id: int) -> Dostignuce | None:
        return self.db.get(Dostignuce, dostignuce_id)

    def add_achievement(self, d: Dostignuce) -> Dostignuce:
        self.db.add(d)
        self.db.flush()
        return d

    def achievements(self, korisnik_id: int, godina: int) -> list[Dostignuce]:
        stmt = (
            select(Dostignuce)
            .where(Dostignuce.korisnik_id == korisnik_id, Dostignuce.godina == godina)
            .order_by(Dostignuce.datum_dodele.desc(), Dostignuce.id.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def achievement_years(self, korisnik_id: int) -> list[int]:
        stmt = (
            select(Dostignuce.godina)
            .where(Dostignuce.korisnik_id == korisnik_id)
            .group_by(Dostignuce.godina)
            .order_by(Dostignuce.godina.desc())
        )
        return [int(g) for g in self.db.execute(stmt).scalars().all()]
