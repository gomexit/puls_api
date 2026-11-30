"""MESECNE RANG LISTE i DOSTIGNUCA (sql/015) za Puls izazov (KVIZ) i Gomex putanju (IGRA).

- Rang lista vazi za kalendarski mesec. Tekuci (i jos nezakljucan) mesec se racuna
  uzivo iz bodova u PULS_IGRA_REZULTATI / PULS_KVIZ_POKUSAJI; zakljucan mesec se cita
  iz PULS_RANG_LISTE.
- Redosled: vise bodova, pa manje ukupno vreme, pa raniji nalog (stabilno).
- Zaposleni koga je HR iskljucio (ISKLJUCEN = 'D') nije na listi. Zaposleni koji se
  sakrio (SAKRIVEN = 'D') se takmici i vidi svoje mesto, a drugi ga vide kao "Zaposleni".
- Pogled PRODAVNICE: prosek bodova po igracu, samo org. jedinice sa bar
  MIN_IGRACA_PRODAVNICA igraca.
- 1. u mesecu posle 00:05 worker zakljucava prethodni mesec, dodeljuje pehare
  (1-3 u kompaniji) i bedz "Prvi u prodavnici", i salje push (ACHIEVEMENT_AWARDED).
- Ostali bedzevi (niz dana, ceo mesec, sve tacno) se dodeljuju odmah, iz igre/kviza."""

import contextlib
import datetime
import re
from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    LeaderboardInvalidMonthError,
    LeaderboardNotAvailableError,
    LeaderboardUserNotFoundError,
)
from app.models.korisnik import Korisnik
from app.models.rang_lista import (
    DOSTIGNUCA,
    DOSTIGNUCE_PRVI_U_PRODAVNICI,
    MODULI,
    PEHARI_PO_MESTU,
    POGLED_KOMPANIJA,
    POGLED_PRODAVNICA,
    POGLED_PRODAVNICE,
    Dostignuce,
    RangLista,
    RangListaKorisnik,
    RangNagrada,
)
from app.models.sistemski_dogadjaj import DOGADJAJ_TIP_ACHIEVEMENT_AWARDED
from app.repositories.configuration_repository import ConfigurationRepository
from app.repositories.leaderboard_repository import LeaderboardRepository
from app.repositories.module_access_repository import ModuleAccessRepository
from app.repositories.system_event_repository import SystemEventRepository
from app.services.module_access_service import ModuleAccessService
from app.services.scoring import days_in_month, month_start, next_month, previous_month

# Prvi mesec sa bodovima (sql/015). Raniji meseci nemaju rang listu.
PRVI_MESEC = datetime.date(2026, 12, 1)
ZAKLJUCAVANJE_POSLE = datetime.timedelta(minutes=5)  # 1. u mesecu u 00:05
TOP_KOMPANIJA = 50
TOP_PRODAVNICE = 20
MAX_PRODAVNICA = 300
MIN_IGRACA_PRODAVNICA = 3
SAKRIVENO_IME = "Zaposleni"
ENTITY = "RANG_LISTA"

_MESEC_RE = re.compile(r"^(\d{4})-(\d{2})$")


def format_month(m: datetime.date) -> str:
    return f"{m.year:04d}-{m.month:02d}"


def _as_date(d) -> datetime.date:
    return d.date() if isinstance(d, datetime.datetime) else d


class LeaderboardService:
    def __init__(
        self,
        db: Session,
        repository: LeaderboardRepository | None = None,
        module_access: ModuleAccessService | None = None,
        event_repository: SystemEventRepository | None = None,
        audit_service=None,
        now_fn: Callable[[], datetime.datetime] | None = None,
    ):
        self.db = db
        self.repo = repository or LeaderboardRepository(db)
        self.module_access = module_access or ModuleAccessService(
            ConfigurationRepository(db), ModuleAccessRepository(db)
        )
        self.events = event_repository or SystemEventRepository(db)
        self._audit = audit_service
        self._now_fn = now_fn or datetime.datetime.now

    # ================================================================ pomocno
    def _require(self, korisnik: Korisnik, modul: str) -> None:
        if modul not in MODULI or not self.module_access.is_enabled(korisnik, modul):
            raise LeaderboardNotAvailableError()

    def parse_month(self, value: str | None) -> datetime.date:
        current = month_start(self._now_fn())
        if value is None or value == "":
            return current
        m = _MESEC_RE.match(value.strip())
        if not m or not 1 <= int(m.group(2)) <= 12:
            raise LeaderboardInvalidMonthError()
        mesec = datetime.date(int(m.group(1)), int(m.group(2)), 1)
        if mesec > current:
            raise LeaderboardInvalidMonthError()
        return mesec

    @staticmethod
    def _full_name(k: Korisnik | None) -> str:
        if k is None:
            return SAKRIVENO_IME
        return f"{(k.ime or '').strip()} {(k.prezime or '').strip()}".strip() or SAKRIVENO_IME

    # ================================================================ racun
    def ranking(self, modul: str, mesec: datetime.date) -> list[dict]:
        """Cela lista za mesec (bez iskljucenih), sortirana, sa mestom u kompaniji i u org. jedinici."""
        if self.repo.is_locked(modul, mesec):
            iskljuceni = self.repo.excluded_ids()
            return [
                {
                    "korisnik_id": int(r.korisnik_id),
                    "bodovi": int(r.bodovi),
                    "broj_ucesca": int(r.broj_ucesca),
                    "ukupno_vreme_ms": int(r.ukupno_vreme_ms),
                    "orgjed_sifra": r.orgjed_sifra,
                    "pozicija": int(r.pozicija_kompanija),
                    "pozicija_orgjed": int(r.pozicija_orgjed) if r.pozicija_orgjed is not None else None,
                }
                for r in self.repo.locked_rows(modul, mesec)
                if int(r.korisnik_id) not in iskljuceni
            ]
        if mesec < PRVI_MESEC:
            return []
        iskljuceni = self.repo.excluded_ids()
        rows = [
            {"korisnik_id": k, "bodovi": b, "broj_ucesca": c, "ukupno_vreme_ms": v, "orgjed_sifra": o}
            for k, b, c, v, o in self.repo.month_totals(modul, mesec)
            if k not in iskljuceni and c > 0
        ]
        rows.sort(key=lambda r: (-r["bodovi"], r["ukupno_vreme_ms"], r["korisnik_id"]))
        po_orgjed: dict[str | None, int] = {}
        for i, r in enumerate(rows, start=1):
            r["pozicija"] = i
            if r["orgjed_sifra"]:
                po_orgjed[r["orgjed_sifra"]] = po_orgjed.get(r["orgjed_sifra"], 0) + 1
                r["pozicija_orgjed"] = po_orgjed[r["orgjed_sifra"]]
            else:
                r["pozicija_orgjed"] = None
        return rows

    @staticmethod
    def store_ranking(rows: list[dict]) -> list[dict]:
        """Org. jedinice sa bar MIN_IGRACA_PRODAVNICA igraca: prosek bodova po igracu."""
        groups: dict[str, list[dict]] = {}
        for r in rows:
            if r["orgjed_sifra"]:
                groups.setdefault(r["orgjed_sifra"], []).append(r)
        out = [
            {
                "orgjed_sifra": sifra,
                "broj_igraca": len(g),
                "prosek_bodova": round(sum(x["bodovi"] for x in g) / len(g)),
                "ukupno_bodova": sum(x["bodovi"] for x in g),
            }
            for sifra, g in groups.items()
            if len(g) >= MIN_IGRACA_PRODAVNICA
        ]
        out.sort(key=lambda s: (-s["prosek_bodova"], -s["broj_igraca"], s["orgjed_sifra"]))
        for i, s in enumerate(out, start=1):
            s["pozicija"] = i
        return out

    # ============================================================= aplikacija
    def leaderboard(self, korisnik: Korisnik, modul: str, mesec_str: str | None, pogled: str) -> dict:
        self._require(korisnik, modul)
        if pogled not in (POGLED_PRODAVNICA, POGLED_KOMPANIJA, POGLED_PRODAVNICE):
            pogled = POGLED_PRODAVNICA
        mesec = self.parse_month(mesec_str)
        now = self._now_fn()
        tekuci = month_start(now)
        rows = self.ranking(modul, mesec)
        moj_id = int(korisnik.id)
        moj = next((r for r in rows if r["korisnik_id"] == moj_id), None)
        moja_orgjed = moj["orgjed_sifra"] if moj else self.repo.primary_orgjed(moj_id)

        if pogled == POGLED_PRODAVNICA:
            izabrani = [r for r in rows if moja_orgjed and r["orgjed_sifra"] == moja_orgjed][:MAX_PRODAVNICA]
        elif pogled == POGLED_KOMPANIJA:
            izabrani = rows[:TOP_KOMPANIJA]
        else:
            izabrani = []

        users = self.repo.users_by_ids({r["korisnik_id"] for r in izabrani} | {moj_id})
        settings = self.repo.settings_for({r["korisnik_id"] for r in izabrani} | {moj_id})
        prodavnice = self.store_ranking(rows)
        orgjed_sifre = {r["orgjed_sifra"] for r in izabrani if r["orgjed_sifra"]} | {moja_orgjed or ""}
        if pogled == POGLED_PRODAVNICE:
            orgjed_sifre |= {s["orgjed_sifra"] for s in prodavnice[:TOP_PRODAVNICE]}
        names = self.repo.orgjed_names(orgjed_sifre)

        def entry(r: dict) -> dict:
            k = r["korisnik_id"]
            s = settings.get(k)
            sakriven = s is not None and s.sakriven == "D"
            ja = k == moj_id
            return {
                "pozicija": r["pozicija"] if pogled == POGLED_KOMPANIJA else r["pozicija_orgjed"] or r["pozicija"],
                "ime": self._full_name(users.get(k)) if (ja or not sakriven) else SAKRIVENO_IME,
                "orgjed_naziv": names.get(r["orgjed_sifra"], r["orgjed_sifra"]) if r["orgjed_sifra"] else None,
                "bodovi": r["bodovi"],
                "broj_ucesca": r["broj_ucesca"],
                "ja": ja,
                "sakriven": sakriven,
            }

        moja_prodavnica = next((s for s in prodavnice if s["orgjed_sifra"] == moja_orgjed), None)
        u_prodavnici = sum(1 for r in rows if moja_orgjed and r["orgjed_sifra"] == moja_orgjed)
        moja_s = settings.get(moj_id)
        nagrade = self.repo.prizes(modul, mesec)
        zakljucano = self.repo.is_locked(modul, mesec)
        preostalo = (next_month(mesec) - now.date()).days if mesec == tekuci else 0
        return {
            "modul": modul,
            "mesec": format_month(mesec),
            "pogled": pogled,
            "zakljucano": zakljucano,
            "tekuci": mesec == tekuci,
            "preostalo_dana": max(0, preostalo),
            "broj_igraca": len(rows),
            "nagrade": [{"pozicija": p, "opis": n.opis} for p, n in sorted(nagrade.items())],
            "moje": {
                "pozicija_kompanija": moj["pozicija"] if moj else None,
                "pozicija_prodavnica": moj["pozicija_orgjed"] if moj else None,
                "bodovi": moj["bodovi"] if moj else 0,
                "broj_ucesca": moj["broj_ucesca"] if moj else 0,
                "broj_u_prodavnici": u_prodavnici,
                "orgjed_naziv": names.get(moja_orgjed, moja_orgjed) if moja_orgjed else None,
                "sakriven": moja_s is not None and moja_s.sakriven == "D",
            },
            "stavke": [entry(r) for r in izabrani],
            "prodavnice": [
                {
                    "pozicija": s["pozicija"],
                    "naziv": names.get(s["orgjed_sifra"], s["orgjed_sifra"]),
                    "broj_igraca": s["broj_igraca"],
                    "prosek_bodova": s["prosek_bodova"],
                    "moja": s["orgjed_sifra"] == moja_orgjed,
                }
                for s in (prodavnice[:TOP_PRODAVNICE] if pogled == POGLED_PRODAVNICE else [])
            ],
            "moja_prodavnica": (
                {
                    "pozicija": moja_prodavnica["pozicija"],
                    "prosek_bodova": moja_prodavnica["prosek_bodova"],
                    "broj_igraca": moja_prodavnica["broj_igraca"],
                    "ukupno_prodavnica": len(prodavnice),
                }
                if moja_prodavnica
                else None
            ),
        }

    def my_position(self, korisnik_id: int, modul: str, mesec: datetime.date | None = None) -> dict:
        """Kratko: moje mesto i bodovi za mesec (plocica, rezultat igre/kviza)."""
        mesec = mesec or month_start(self._now_fn())
        rows = self.ranking(modul, mesec)
        moj = next((r for r in rows if r["korisnik_id"] == int(korisnik_id)), None)
        return {
            "mesec": format_month(mesec),
            "bodovi": moj["bodovi"] if moj else 0,
            "pozicija_kompanija": moj["pozicija"] if moj else None,
            "pozicija_prodavnica": moj["pozicija_orgjed"] if moj else None,
            "broj_igraca": len(rows),
        }

    def tile_label(self, korisnik: Korisnik, modul: str) -> str | None:
        """'4. u prodavnici' za plocicu na Pocetnoj (ili None ako jos nema bodova)."""
        try:
            p = self.my_position(int(korisnik.id), modul)
        except Exception:  # plocica nikad ne sme da obori Pocetnu
            return None
        if p["pozicija_prodavnica"]:
            return f"{p['pozicija_prodavnica']}. u prodavnici"
        if p["pozicija_kompanija"]:
            return f"{p['pozicija_kompanija']}. u kompaniji"
        return None

    # ========================================================== podesavanja
    def get_settings(self, korisnik: Korisnik) -> dict:
        s = self.repo.get_setting(int(korisnik.id))
        return {"sakriven": s is not None and s.sakriven == "D"}

    def set_hidden(self, korisnik: Korisnik, sakriven: bool) -> dict:
        try:
            now = self._now_fn()
            s = self.repo.get_setting(int(korisnik.id))
            if s is None:
                s = self.repo.add_setting(
                    RangListaKorisnik(
                        korisnik_id=int(korisnik.id),
                        sakriven="D" if sakriven else "N",
                        iskljucen="N",
                        razlog=None,
                        izmenio_platni_broj=korisnik.platni_broj,
                        datum_izmene=now,
                    )
                )
            else:
                s.sakriven = "D" if sakriven else "N"
                s.izmenio_platni_broj = korisnik.platni_broj
                s.datum_izmene = now
            self.db.flush()
            self.db.commit()
            return {"sakriven": s.sakriven == "D"}
        except Exception:
            self.db.rollback()
            raise

    # ============================================================ dostignuca
    def award(
        self,
        korisnik_id: int,
        sifra: str,
        modul: str,
        mesec: datetime.date,
        pozicija: int | None = None,
        bodovi: int | None = None,
        orgjed_sifra: str | None = None,
    ) -> Dostignuce | None:
        """Dodeli dostignuce (idempotentno) i zakaci push. BEZ commit-a.

        Upis ide u SAVEPOINT: ako paralelni zahtev vec upise isto dostignuce (UQ), ponistava se
        samo taj upis, a resenje nivoa / zavrsetak kviza ostaje."""
        if self.repo.get_achievement(korisnik_id, sifra, modul, mesec) is not None:
            return None
        begin_nested = getattr(self.db, "begin_nested", None)
        try:
            with begin_nested() if begin_nested else contextlib.nullcontext():
                return self._insert_achievement(korisnik_id, sifra, modul, mesec, pozicija, bodovi, orgjed_sifra)
        except IntegrityError:
            return None

    def _insert_achievement(self, korisnik_id, sifra, modul, mesec, pozicija, bodovi, orgjed_sifra) -> Dostignuce:
        now = self._now_fn()
        d = self.repo.add_achievement(
            Dostignuce(
                korisnik_id=korisnik_id,
                sifra=sifra,
                modul=modul,
                mesec=mesec,
                godina=mesec.year,
                pozicija=pozicija,
                bodovi=bodovi,
                orgjed_sifra=orgjed_sifra,
                datum_dodele=now,
            )
        )
        self.events.enqueue_if_absent(
            f"ACHIEVEMENT_AWARDED:{int(d.id)}", DOGADJAJ_TIP_ACHIEVEMENT_AWARDED, int(d.id), None, now
        )
        return d

    def achievements(self, korisnik: Korisnik, godina: int | None) -> dict:
        godina = godina or self._now_fn().year
        stavke = self.repo.achievements(int(korisnik.id), godina)
        godine = sorted(set(self.repo.achievement_years(int(korisnik.id))) | {godina}, reverse=True)
        broj: dict[str, int] = {}
        for d in stavke:
            broj[d.sifra] = broj.get(d.sifra, 0) + 1
        return {
            "godina": godina,
            "godine": godine,
            "ukupno": len(stavke),
            "katalog": [
                {"sifra": sifra, "naziv": naziv, "opis": opis, "broj": broj.get(sifra, 0)}
                for sifra, (naziv, opis) in DOSTIGNUCA.items()
            ],
            "stavke": [achievement_view(d) for d in stavke],
        }

    # ========================================================== zakljucavanje
    def lock_due_months(self) -> dict:
        """Zakljucava prethodni mesec (od 1. u mesecu u 00:05), dodeljuje pehare i
        bedz "Prvi u prodavnici". Idempotentno; BEZ commit-a (poziva worker)."""
        now = self._now_fn()
        prethodni = previous_month(month_start(now))
        rok = datetime.datetime.combine(next_month(prethodni), datetime.time()) + ZAKLJUCAVANJE_POSLE
        if prethodni < PRVI_MESEC or now < rok:
            return {"locked": 0, "awarded": 0}
        locked = awarded = 0
        for modul in MODULI:
            if self.repo.is_locked(modul, prethodni):
                continue
            rows = self.ranking(modul, prethodni)
            if not rows:
                continue
            self.repo.add_locked(
                [
                    RangLista(
                        modul=modul,
                        mesec=prethodni,
                        korisnik_id=r["korisnik_id"],
                        orgjed_sifra=r["orgjed_sifra"],
                        bodovi=r["bodovi"],
                        broj_ucesca=r["broj_ucesca"],
                        ukupno_vreme_ms=r["ukupno_vreme_ms"],
                        pozicija_kompanija=r["pozicija"],
                        pozicija_orgjed=r["pozicija_orgjed"],
                        datum_zakljucavanja=now,
                    )
                    for r in rows
                ]
            )
            locked += 1
            for r in rows[:3]:
                if self.award(
                    r["korisnik_id"], PEHARI_PO_MESTU[r["pozicija"]], modul, prethodni,
                    pozicija=r["pozicija"], bodovi=r["bodovi"], orgjed_sifra=r["orgjed_sifra"],
                ):
                    awarded += 1
            po_orgjed: dict[str, int] = {}
            for r in rows:
                if r["orgjed_sifra"]:
                    po_orgjed[r["orgjed_sifra"]] = po_orgjed.get(r["orgjed_sifra"], 0) + 1
            for r in rows:
                if r["pozicija_orgjed"] == 1 and po_orgjed.get(r["orgjed_sifra"], 0) >= MIN_IGRACA_PRODAVNICA:
                    if self.award(
                        r["korisnik_id"], DOSTIGNUCE_PRVI_U_PRODAVNICI, modul, prethodni,
                        pozicija=1, bodovi=r["bodovi"], orgjed_sifra=r["orgjed_sifra"],
                    ):
                        awarded += 1
        return {"locked": locked, "awarded": awarded}

    # ================================================================= admin
    def admin_leaderboard(self, modul: str, mesec_str: str | None) -> dict:
        if modul not in MODULI:
            raise LeaderboardNotAvailableError()
        mesec = self.parse_month(mesec_str)
        rows = self.ranking(modul, mesec)
        users = self.repo.users_by_ids({r["korisnik_id"] for r in rows})
        settings = self.repo.settings_for({r["korisnik_id"] for r in rows})
        names = self.repo.orgjed_names({r["orgjed_sifra"] for r in rows if r["orgjed_sifra"]})
        nagrade = self.repo.prizes(modul, mesec)
        return {
            "modul": modul,
            "mesec": format_month(mesec),
            "zakljucano": self.repo.is_locked(modul, mesec),
            "nagrade": [{"pozicija": p, "opis": n.opis} for p, n in sorted(nagrade.items())],
            "stavke": [
                {
                    "pozicija": r["pozicija"],
                    "pozicija_prodavnica": r["pozicija_orgjed"],
                    "korisnik_id": r["korisnik_id"],
                    "platni_broj": users[r["korisnik_id"]].platni_broj if r["korisnik_id"] in users else None,
                    "ime": self._full_name(users.get(r["korisnik_id"])),
                    "orgjed_sifra": r["orgjed_sifra"],
                    "orgjed_naziv": names.get(r["orgjed_sifra"]) if r["orgjed_sifra"] else None,
                    "bodovi": r["bodovi"],
                    "broj_ucesca": r["broj_ucesca"],
                    "ukupno_vreme_ms": r["ukupno_vreme_ms"],
                    "sakriven": r["korisnik_id"] in settings and settings[r["korisnik_id"]].sakriven == "D",
                }
                for r in rows
            ],
        }

    def admin_excluded(self) -> list[dict]:
        settings = [s for s in self.repo.settings_for(None).values() if s.iskljucen == "D"]
        users = self.repo.users_by_ids({int(s.korisnik_id) for s in settings})
        return [
            {
                "korisnik_id": int(s.korisnik_id),
                "platni_broj": users[int(s.korisnik_id)].platni_broj if int(s.korisnik_id) in users else None,
                "ime": self._full_name(users.get(int(s.korisnik_id))),
                "razlog": s.razlog,
                "izmenio_platni_broj": s.izmenio_platni_broj,
                "datum_izmene": s.datum_izmene,
            }
            for s in settings
        ]

    def admin_set_excluded(self, actor: Korisnik, platni_broj: str, iskljucen: bool, razlog: str | None) -> dict:
        try:
            k = self.repo.users_by_platni_broj(platni_broj.strip())
            if k is None:
                raise LeaderboardUserNotFoundError()
            now = self._now_fn()
            s = self.repo.get_setting(int(k.id))
            if s is None:
                s = self.repo.add_setting(
                    RangListaKorisnik(
                        korisnik_id=int(k.id), sakriven="N", iskljucen="N", razlog=None,
                        izmenio_platni_broj=None, datum_izmene=now,
                    )
                )
            s.iskljucen = "D" if iskljucen else "N"
            s.razlog = (razlog or "").strip() or None
            s.izmenio_platni_broj = actor.platni_broj
            s.datum_izmene = now
            self._log(actor, "RANG_LISTA_ISKLJUCENJE" if iskljucen else "RANG_LISTA_VRACANJE",
                      str(int(k.id)), f"platni_broj={k.platni_broj}")
            self.db.flush()
            self.db.commit()
            return {"korisnik_id": int(k.id), "platni_broj": k.platni_broj, "iskljucen": s.iskljucen == "D", "razlog": s.razlog}
        except Exception:
            self.db.rollback()
            raise

    def admin_prizes(self, modul: str, mesec_str: str | None) -> dict:
        if modul not in MODULI:
            raise LeaderboardNotAvailableError()
        mesec = self._parse_month_any(mesec_str)
        nagrade = self.repo.prizes(modul, mesec)
        return {
            "modul": modul,
            "mesec": format_month(mesec),
            "nagrade": [{"pozicija": p, "opis": nagrade[p].opis if p in nagrade else None} for p in (1, 2, 3)],
        }

    def admin_set_prizes(self, actor: Korisnik, modul: str, mesec_str: str, opisi: dict[int, str | None]) -> dict:
        """opisi: {1: 'Vaučer 5.000 din', 2: None, ...} - None ili prazno brise nagradu."""
        if modul not in MODULI:
            raise LeaderboardNotAvailableError()
        try:
            mesec = self._parse_month_any(mesec_str)
            now = self._now_fn()
            postojece = self.repo.prizes(modul, mesec)
            for pozicija, opis in opisi.items():
                if pozicija not in (1, 2, 3):
                    continue
                tekst = (opis or "").strip()
                n = postojece.get(pozicija)
                if not tekst:
                    if n is not None:
                        self.repo.delete_prize(n)
                    continue
                if n is None:
                    self.repo.add_prize(
                        RangNagrada(
                            modul=modul, mesec=mesec, pozicija=pozicija, opis=tekst[:500],
                            kreirao_platni_broj=actor.platni_broj, izmenio_platni_broj=actor.platni_broj,
                            datum_kreiranja=now, datum_izmene=now,
                        )
                    )
                else:
                    n.opis = tekst[:500]
                    n.izmenio_platni_broj = actor.platni_broj
                    n.datum_izmene = now
            self._log(actor, "RANG_LISTA_NAGRADE", f"{modul}:{format_month(mesec)}", None)
            self.db.flush()
            self.db.commit()
            return self.admin_prizes(modul, format_month(mesec))
        except Exception:
            self.db.rollback()
            raise

    def _parse_month_any(self, value: str | None) -> datetime.date:
        """Kao parse_month, ali dozvoljava i buduci mesec (nagrada se moze uneti unapred)."""
        if value is None or value == "":
            return month_start(self._now_fn())
        m = _MESEC_RE.match(value.strip())
        if not m or not 1 <= int(m.group(2)) <= 12:
            raise LeaderboardInvalidMonthError()
        return datetime.date(int(m.group(1)), int(m.group(2)), 1)

    def _log(self, actor: Korisnik, akcija: str, entitet_id: str, detalji: str | None) -> None:
        if self._audit is None:
            from app.core.config import get_settings
            from app.repositories.audit_repository import AuditRepository
            from app.services.audit_service import AuditService

            self._audit = AuditService(AuditRepository(self.db), izvor=get_settings().audit_source)
        self._audit.log(
            akcija, korisnik_id=actor.id, platni_broj=actor.platni_broj,
            tip_entiteta=ENTITY, entitet_id=entitet_id, detalji=detalji,
        )


def achievement_view(d: Dostignuce) -> dict:
    naziv, opis = DOSTIGNUCA.get(d.sifra, (d.sifra, ""))
    mesec = _as_date(d.mesec)
    return {
        "id": int(d.id),
        "sifra": d.sifra,
        "naziv": naziv,
        "opis": opis,
        "modul": d.modul,
        "mesec": format_month(mesec),
        "pozicija": int(d.pozicija) if d.pozicija is not None else None,
        "bodovi": int(d.bodovi) if d.bodovi is not None else None,
        "datum_dodele": d.datum_dodele,
    }


__all__ = ["LeaderboardService", "achievement_view", "format_month", "days_in_month"]
