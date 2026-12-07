"""MOJE POGODNOSTI - admin (GMX Portal, admin ili HR).

- Pogodnosti: lista, nova, izmena (naziv, opis, kontakt sluzbe, redosled, aktivnost).
- Kategorije partnera (sifarnik): lista, nova, izmena. Brisanja nema.
- Partneri: lista po pogodnosti (i neaktivni), novi, izmena. Brisanja nema; neaktivan
  partner se ne prikazuje u aplikaciji.
Svaka izmena ide u audit (bez sadrzaja teksta)."""

import datetime
import re
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    BenefitCategoryAlreadyExistsError,
    BenefitCategoryNotFoundError,
    BenefitNotFoundError,
    BenefitPartnerNotFoundError,
    ValidationBusinessError,
)
from app.models.korisnik import Korisnik
from app.models.pogodnost import Pogodnost, PogodnostKategorija, PogodnostPartner
from app.repositories.audit_repository import AuditRepository
from app.repositories.benefit_repository import BenefitRepository
from app.services.audit_service import AuditService
from app.services.benefit_service import partner_view
from app.services.kudos_service import clean_text

PHONE_RE = re.compile(r"^[0-9+/()\- ]{3,30}$")
ENTITY_BENEFIT = "POGODNOST"
ENTITY_CATEGORY = "POGODNOST_KATEGORIJA"
ENTITY_PARTNER = "POGODNOST_PARTNER"
AUDIT_BENEFIT_CREATED = "ADMIN_BENEFIT_CREATED"
AUDIT_BENEFIT_UPDATED = "ADMIN_BENEFIT_UPDATED"
AUDIT_CATEGORY_CREATED = "ADMIN_BENEFIT_CATEGORY_CREATED"
AUDIT_CATEGORY_UPDATED = "ADMIN_BENEFIT_CATEGORY_UPDATED"
AUDIT_PARTNER_CREATED = "ADMIN_BENEFIT_PARTNER_CREATED"
AUDIT_PARTNER_UPDATED = "ADMIN_BENEFIT_PARTNER_UPDATED"


def _flag(value: bool) -> str:
    return "D" if value else "N"


def _audit_fields(obj) -> dict:
    return {
        "kreirao_platni_broj": obj.kreirao_platni_broj,
        "izmenio_platni_broj": obj.izmenio_platni_broj,
        "datum_kreiranja": obj.datum_kreiranja,
        "datum_izmene": obj.datum_izmene,
    }


def benefit_view(p: Pogodnost, broj_partnera: int = 0) -> dict:
    return {
        "id": int(p.id),
        "naziv": p.naziv,
        "kratak_opis": p.kratak_opis,
        "opis": p.opis,
        "kontakt_sluzba": p.kontakt_sluzba,
        "kontakt_telefon": p.kontakt_telefon,
        "redosled": int(p.redosled),
        "aktivna": p.aktivna == "D",
        "broj_partnera": broj_partnera,
        **_audit_fields(p),
    }


def category_view(k: PogodnostKategorija) -> dict:
    return {"id": int(k.id), "naziv": k.naziv, "redosled": int(k.redosled), "aktivna": k.aktivna == "D",
            **_audit_fields(k)}


def admin_partner_view(x: PogodnostPartner, names: dict[int, str]) -> dict:
    return {
        **partner_view(x),
        "pogodnost_id": int(x.pogodnost_id),
        "kategorija_id": int(x.kategorija_id),
        "kategorija_naziv": names.get(int(x.kategorija_id), ""),
        "redosled": int(x.redosled),
        "aktivan": x.aktivan == "D",
        **_audit_fields(x),
    }


class BenefitAdminService:
    def __init__(
        self,
        db: Session,
        repository: BenefitRepository | None = None,
        audit_service: AuditService | None = None,
        now_fn: Callable[[], datetime.datetime] | None = None,
    ):
        self.db = db
        self.repo = repository or BenefitRepository(db)
        self.audit_service = audit_service or AuditService(AuditRepository(db), izvor=get_settings().audit_source)
        self._now_fn = now_fn or datetime.datetime.now

    # ============================================================ validacija
    @staticmethod
    def _text(value: str | None, max_len: int, label: str) -> str:
        text = clean_text(value)
        if not text or len(text) > max_len:
            raise ValidationBusinessError(f"{label}: obavezno, najviše {max_len} znakova.")
        return text

    @staticmethod
    def _optional(value: str | None, max_len: int, label: str) -> str | None:
        text = clean_text(value)
        if not text:
            return None
        if len(text) > max_len:
            raise ValidationBusinessError(f"{label}: najviše {max_len} znakova.")
        return text

    @staticmethod
    def _phone(value: str | None, label: str) -> str | None:
        text = " ".join((value or "").split())
        if not text:
            return None
        if not PHONE_RE.match(text) or not any(c.isdigit() for c in text):
            raise ValidationBusinessError(f"{label}: samo cifre, razmak i + / - ( ), najviše 30 znakova.")
        return text

    def _transaction(self, work: Callable[[], dict]) -> dict:
        try:
            view = work()
            self.db.commit()
            return view
        except Exception:
            self.db.rollback()
            raise

    def _audit(self, actor: Korisnik, akcija: str, tip: str, entitet_id: int, detalji: str) -> None:
        self.audit_service.log(
            akcija,
            korisnik_id=actor.id,
            platni_broj=actor.platni_broj,
            tip_entiteta=tip,
            entitet_id=str(entitet_id),
            detalji=detalji,
        )

    # ============================================================ pogodnosti
    def list_benefits(self) -> list[dict]:
        rows = self.repo.list_benefits()
        counts = self.repo.active_partner_counts([int(p.id) for p in rows])
        return [benefit_view(p, counts.get(int(p.id), 0)) for p in rows]

    def get_benefit(self, benefit_id: int) -> dict:
        p = self.repo.get_benefit(benefit_id)
        if p is None:
            raise BenefitNotFoundError()
        counts = self.repo.active_partner_counts([int(p.id)])
        names = {int(k.id): k.naziv for k in self.repo.list_categories()}
        view = benefit_view(p, counts.get(int(p.id), 0))
        view["partneri"] = [admin_partner_view(x, names) for x in self.repo.list_partners(int(p.id))]
        return view

    def _benefit_fields(self, data: dict) -> dict:
        return {
            "naziv": self._text(data.get("naziv"), 100, "Naziv"),
            "kratak_opis": self._optional(data.get("kratak_opis"), 300, "Kratak opis"),
            "opis": self._text(data.get("opis"), 2000, "Opis"),
            "kontakt_sluzba": self._optional(data.get("kontakt_sluzba"), 100, "Služba za pomoć"),
            "kontakt_telefon": self._phone(data.get("kontakt_telefon"), "Telefon za pomoć"),
            "redosled": int(data.get("redosled") or 0),
            "aktivna": _flag(bool(data.get("aktivna", True))),
        }

    def create_benefit(self, actor: Korisnik, data: dict) -> dict:
        fields = self._benefit_fields(data)

        def work() -> dict:
            now = self._now_fn()
            p = self.repo.add(Pogodnost(**fields, kreirao_platni_broj=actor.platni_broj,
                                        izmenio_platni_broj=actor.platni_broj, datum_kreiranja=now,
                                        datum_izmene=now))
            self._audit(actor, AUDIT_BENEFIT_CREATED, ENTITY_BENEFIT, int(p.id), f"aktivna={p.aktivna}")
            return benefit_view(p)

        return self._transaction(work)

    def update_benefit(self, actor: Korisnik, benefit_id: int, data: dict) -> dict:
        fields = self._benefit_fields(data)

        def work() -> dict:
            p = self.repo.get_benefit_for_update(benefit_id)
            if p is None:
                raise BenefitNotFoundError()
            if any(getattr(p, k) != v for k, v in fields.items()):
                for k, v in fields.items():
                    setattr(p, k, v)
                p.izmenio_platni_broj = actor.platni_broj
                p.datum_izmene = self._now_fn()
                self.db.flush()
                self._audit(actor, AUDIT_BENEFIT_UPDATED, ENTITY_BENEFIT, int(p.id), f"aktivna={p.aktivna}")
            counts = self.repo.active_partner_counts([int(p.id)])
            return benefit_view(p, counts.get(int(p.id), 0))

        return self._transaction(work)

    # ============================================================ kategorije
    def list_categories(self, aktivna: bool | None = None) -> list[dict]:
        return [category_view(k) for k in self.repo.list_categories(None if aktivna is None else _flag(aktivna))]

    def create_category(self, actor: Korisnik, naziv: str, redosled: int, aktivna: bool) -> dict:
        naziv = self._text(naziv, 100, "Naziv")

        def work() -> dict:
            if self.repo.category_by_name(naziv) is not None:
                raise BenefitCategoryAlreadyExistsError()
            now = self._now_fn()
            k = self.repo.add(PogodnostKategorija(naziv=naziv, redosled=redosled, aktivna=_flag(aktivna),
                                                  kreirao_platni_broj=actor.platni_broj,
                                                  izmenio_platni_broj=actor.platni_broj,
                                                  datum_kreiranja=now, datum_izmene=now))
            self._audit(actor, AUDIT_CATEGORY_CREATED, ENTITY_CATEGORY, int(k.id), f"aktivna={k.aktivna}")
            return category_view(k)

        return self._transaction(work)

    def update_category(self, actor: Korisnik, kategorija_id: int, naziv: str, redosled: int,
                        aktivna: bool) -> dict:
        naziv = self._text(naziv, 100, "Naziv")

        def work() -> dict:
            k = self.repo.get_category_for_update(kategorija_id)
            if k is None:
                raise BenefitCategoryNotFoundError()
            other = self.repo.category_by_name(naziv)
            if other is not None and int(other.id) != int(k.id):
                raise BenefitCategoryAlreadyExistsError()
            flag = _flag(aktivna)
            if (k.naziv, int(k.redosled), k.aktivna) != (naziv, redosled, flag):
                k.naziv, k.redosled, k.aktivna = naziv, redosled, flag
                k.izmenio_platni_broj = actor.platni_broj
                k.datum_izmene = self._now_fn()
                self.db.flush()
                self._audit(actor, AUDIT_CATEGORY_UPDATED, ENTITY_CATEGORY, int(k.id), f"aktivna={flag}")
            return category_view(k)

        return self._transaction(work)

    # ============================================================== partneri
    def _partner_fields(self, data: dict) -> dict:
        kategorija_id = data.get("kategorija_id")
        if kategorija_id is None or self.repo.get_category(int(kategorija_id)) is None:
            raise BenefitCategoryNotFoundError()
        return {
            "kategorija_id": int(kategorija_id),
            "naziv": self._text(data.get("naziv"), 200, "Naziv partnera"),
            "adresa": self._optional(data.get("adresa"), 200, "Adresa"),
            "mesto": self._optional(data.get("mesto"), 100, "Mesto"),
            "telefon": self._phone(data.get("telefon"), "Telefon"),
            "telefon_dodatni": self._phone(data.get("telefon_dodatni"), "Dodatni telefon"),
            "napomena": self._optional(data.get("napomena"), 300, "Napomena"),
            "redosled": int(data.get("redosled") or 0),
            "aktivan": _flag(bool(data.get("aktivan", True))),
        }

    def _names(self) -> dict[int, str]:
        return {int(k.id): k.naziv for k in self.repo.list_categories()}

    def list_partners(self, benefit_id: int, aktivan: bool | None = None) -> list[dict]:
        if self.repo.get_benefit(benefit_id) is None:
            raise BenefitNotFoundError()
        names = self._names()
        flag = None if aktivan is None else _flag(aktivan)
        return [admin_partner_view(x, names) for x in self.repo.list_partners(benefit_id, flag)]

    def create_partner(self, actor: Korisnik, benefit_id: int, data: dict) -> dict:
        def work() -> dict:
            if self.repo.get_benefit(benefit_id) is None:
                raise BenefitNotFoundError()
            fields = self._partner_fields(data)
            now = self._now_fn()
            x = self.repo.add(PogodnostPartner(pogodnost_id=benefit_id, **fields,
                                               kreirao_platni_broj=actor.platni_broj,
                                               izmenio_platni_broj=actor.platni_broj,
                                               datum_kreiranja=now, datum_izmene=now))
            self._audit(actor, AUDIT_PARTNER_CREATED, ENTITY_PARTNER, int(x.id),
                        f"pogodnost_id={benefit_id}; aktivan={x.aktivan}")
            return admin_partner_view(x, self._names())

        return self._transaction(work)

    def update_partner(self, actor: Korisnik, benefit_id: int, partner_id: int, data: dict) -> dict:
        def work() -> dict:
            x = self.repo.get_partner_for_update(partner_id)
            if x is None or int(x.pogodnost_id) != benefit_id:
                raise BenefitPartnerNotFoundError()
            fields = self._partner_fields(data)
            if any(getattr(x, k) != v for k, v in fields.items()):
                for k, v in fields.items():
                    setattr(x, k, v)
                x.izmenio_platni_broj = actor.platni_broj
                x.datum_izmene = self._now_fn()
                self.db.flush()
                self._audit(actor, AUDIT_PARTNER_UPDATED, ENTITY_PARTNER, int(x.id),
                            f"pogodnost_id={benefit_id}; aktivan={x.aktivan}")
            return admin_partner_view(x, self._names())

        return self._transaction(work)

