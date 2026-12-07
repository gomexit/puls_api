"""MOJE POGODNOSTI - zaposleni (Bearer).

- Modul vidi zaposleni kome je POGODNOSTI ukljucen; inace 404 BENEFIT_NOT_AVAILABLE.
- Za sada postoji jedna vrsta pogodnosti ("Administrativna zabrana"): opis pravila,
  kontakt sluzbe za pomoc (samo sluzba i broj, bez imena) i partneri po kategorijama.
- Aplikacija vidi samo aktivne pogodnosti, aktivne kategorije i aktivne partnere.
- Podaci su isti za sve zaposlene; nema licnih podataka ni evidencije koriscenja."""

from sqlalchemy.orm import Session

from app.core.exceptions import BenefitNotAvailableError, BenefitNotFoundError
from app.models.korisnik import Korisnik
from app.models.pogodnost import Pogodnost, PogodnostKategorija, PogodnostPartner
from app.repositories.benefit_repository import BenefitRepository
from app.repositories.configuration_repository import ConfigurationRepository
from app.repositories.module_access_repository import ModuleAccessRepository
from app.services.module_access_service import ModuleAccessService

MODULE_CODE = "POGODNOSTI"


def contact_view(p: Pogodnost) -> dict | None:
    if not p.kontakt_telefon and not p.kontakt_sluzba:
        return None
    return {"sluzba": p.kontakt_sluzba, "telefon": p.kontakt_telefon}


def partner_view(x: PogodnostPartner) -> dict:
    return {
        "id": int(x.id),
        "naziv": x.naziv,
        "adresa": x.adresa,
        "mesto": x.mesto,
        "telefon": x.telefon,
        "telefon_dodatni": x.telefon_dodatni,
        "napomena": x.napomena,
    }


def group_by_category(categories: list[PogodnostKategorija], partners: list[PogodnostPartner]) -> list[dict]:
    """Kategorije u redosledu sifarnika, svaka sa svojim partnerima; prazne se izostavljaju."""
    by_cat: dict[int, list[dict]] = {}
    for x in partners:
        by_cat.setdefault(int(x.kategorija_id), []).append(partner_view(x))
    return [
        {"id": int(k.id), "naziv": k.naziv, "partneri": by_cat[int(k.id)]}
        for k in categories
        if int(k.id) in by_cat
    ]


class BenefitService:
    def __init__(
        self,
        db: Session,
        repository: BenefitRepository | None = None,
        module_access: ModuleAccessService | None = None,
    ):
        self.db = db
        self.repo = repository or BenefitRepository(db)
        self.module_access = module_access or ModuleAccessService(
            ConfigurationRepository(db), ModuleAccessRepository(db)
        )

    def _require_module(self, korisnik: Korisnik) -> None:
        if not self.module_access.is_enabled(korisnik, MODULE_CODE):
            raise BenefitNotAvailableError()

    def list(self, korisnik: Korisnik) -> list[dict]:
        self._require_module(korisnik)
        rows = self.repo.list_benefits("D")
        counts = self.repo.active_partner_counts([int(p.id) for p in rows])
        return [
            {
                "id": int(p.id),
                "naziv": p.naziv,
                "kratak_opis": p.kratak_opis,
                "broj_partnera": counts.get(int(p.id), 0),
            }
            for p in rows
        ]

    def detail(self, korisnik: Korisnik, benefit_id: int) -> dict:
        self._require_module(korisnik)
        p = self.repo.get_benefit(benefit_id)
        if p is None or p.aktivna != "D":
            raise BenefitNotFoundError()
        kategorije = group_by_category(self.repo.list_categories("D"), self.repo.list_partners(int(p.id), "D"))
        return {
            "id": int(p.id),
            "naziv": p.naziv,
            "kratak_opis": p.kratak_opis,
            "opis": p.opis,
            "kontakt": contact_view(p),
            "kategorije": kategorije,
        }
