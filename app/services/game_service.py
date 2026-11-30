"""GOMEX PUTANJA - zaposleni (Bearer).

- Igru vidi zaposleni kome je modul IGRA ukljucen; inace 404 GAME_NOT_AVAILABLE.
- Jedan nivo dnevno, isti za sve. Nivo pravi server sam (game_generator) pri prvom
  pokretanju tog dana; isti datum uvek daje isti nivo.
- Igra se koliko god puta; racuna se PRVO ispravno resenje. Vreme meri server: od
  poslednjeg pokretanja pre resenja do prijema resenja. Resenje proverava server.
- Rezultat: moje vreme, prosek moje prodavnice (od MIN_RESENJA_ZA_PROSEK resenja) i
  niz dana zaredom.
- sql/015: svaki dan u mesecu je nivo (1-31) i svaki je tezi od prethodnog. Propusten
  nivo moze da se resi do kraja meseca za pola bodova (NADOKNADA), buduci je zakljucan.
  Prvo resenje dobija bodove (app/services/scoring.py) koji ulaze u mesecnu rang listu;
  niz dana racuna samo resenja na sam dan. Bedzevi: NIZ_7, NIZ_30, SVI_NIVOI_MESECA."""

import datetime
import json
import logging
from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    GameInvalidPathError,
    GameLevelExpiredError,
    GameLevelLockedError,
    GameNotAvailableError,
    GameNotStartedError,
)
from app.models.igra import REZULTAT_RESEN, REZULTAT_U_TOKU, IgraNivo, IgraRezultat
from app.models.korisnik import Korisnik
from app.repositories.configuration_repository import ConfigurationRepository
from app.repositories.game_repository import GameRepository
from app.repositories.module_access_repository import ModuleAccessRepository
from app.models.rang_lista import (
    DOSTIGNUCE_NIZ_7,
    DOSTIGNUCE_NIZ_30,
    DOSTIGNUCE_SVI_NIVOI_MESECA,
    MODUL_IGRA,
)
from app.services import game_generator, scoring
from app.services.module_access_service import ModuleAccessService

MODULE_CODE = "IGRA"
MIN_RESENJA_ZA_PROSEK = 3
NIZ_MAX_DANA = 366

STATUS_NIJE_POCETO = "NIJE_POCETO"
STATUS_U_TOKU = "U_TOKU"
STATUS_RESENO = "RESENO"

# Stanje nivoa na mapi meseca.
MAPA_RESENO = "RESENO"  # reseno na sam dan
MAPA_NADOKNADJENO = "NADOKNADJENO"  # reseno kasnije, pola bodova
MAPA_PROPUSTENO = "PROPUSTENO"  # prosao dan, moze da se odigra do kraja meseca
MAPA_DANAS = "DANAS"
MAPA_ZAKLJUCANO = "ZAKLJUCANO"  # buduci dan


class GameService:
    def __init__(
        self,
        db: Session,
        repository: GameRepository | None = None,
        module_access: ModuleAccessService | None = None,
        now_fn: Callable[[], datetime.datetime] | None = None,
        leaderboard=None,
    ):
        self.db = db
        self.repo = repository or GameRepository(db)
        self.module_access = module_access or ModuleAccessService(
            ConfigurationRepository(db), ModuleAccessRepository(db)
        )
        self._now_fn = now_fn or datetime.datetime.now
        self._leaderboard = leaderboard

    @property
    def leaderboard(self):
        if self._leaderboard is None:
            from app.services.leaderboard_service import LeaderboardService

            self._leaderboard = LeaderboardService(self.db, module_access=self.module_access, now_fn=self._now_fn)
        return self._leaderboard

    def _require_module(self, korisnik: Korisnik) -> None:
        if not self.module_access.is_enabled(korisnik, MODULE_CODE):
            raise GameNotAvailableError()

    # ================================================================ pregled
    def daily(self, korisnik: Korisnik) -> dict:
        """Stanje danasnjeg nivoa za mene. Bez upisa u bazu."""
        self._require_module(korisnik)
        today = self._now_fn().date()
        nivo = self.repo.get_level(today)
        rezultat = self.repo.get_result(int(nivo.id), int(korisnik.id)) if nivo is not None else None
        return self._summary(korisnik, today, nivo, rezultat)

    def badge_count(self, korisnik: Korisnik) -> int:
        """1 dok danasnji nivo nije resen (za "Moj kutak")."""
        today = self._now_fn().date()
        nivo = self.repo.get_level(today)
        if nivo is None:
            return 1
        rezultat = self.repo.get_result(int(nivo.id), int(korisnik.id))
        return 0 if rezultat is not None and rezultat.status == REZULTAT_RESEN else 1

    def _summary(self, korisnik: Korisnik, today: datetime.date, nivo, rezultat) -> dict:
        velicina, broj_tacaka, _ = game_generator.difficulty(today)
        if nivo is not None:
            velicina = int(nivo.velicina)
        if rezultat is None:
            status = STATUS_NIJE_POCETO
        elif rezultat.status == REZULTAT_RESEN:
            status = STATUS_RESENO
        else:
            status = STATUS_U_TOKU
        prosek, broj_resenih = None, None
        if nivo is not None and rezultat is not None and rezultat.orgjed_sifra:
            count, avg = self.repo.orgjed_average(int(nivo.id), rezultat.orgjed_sifra)
            broj_resenih = count
            if count >= MIN_RESENJA_ZA_PROSEK and avg is not None:
                prosek = round(avg)
        return {
            "datum": today,
            "velicina": velicina,
            "broj_tacaka": broj_tacaka,
            "status": status,
            "moje_vreme_ms": int(rezultat.trajanje_ms) if status == STATUS_RESENO else None,
            "niz_dana": self._streak(int(korisnik.id), today),
            "prosek_orgjed_ms": prosek,
            "broj_resenih_orgjed": broj_resenih,
            "redni_broj": today.day,
            "bodovi": int(rezultat.bodovi or 0) if status == STATUS_RESENO else 0,
            "nadoknada": status == STATUS_RESENO and rezultat.nadoknada == "D",
        }

    def _streak(self, korisnik_id: int, today: datetime.date) -> int:
        dani = self.repo.solved_dates(korisnik_id, today - datetime.timedelta(days=NIZ_MAX_DANA))
        dan = today if today in dani else today - datetime.timedelta(days=1)
        niz = 0
        while dan in dani:
            niz += 1
            dan -= datetime.timedelta(days=1)
        return niz

    # =========================================================== mapa meseca
    def month(self, korisnik: Korisnik) -> dict:
        """Svi nivoi tekuceg meseca sa mojim stanjem i bodovima. Bez upisa u bazu."""
        self._require_module(korisnik)
        now = self._now_fn()
        today = now.date()
        mesec = scoring.month_start(today)
        broj_dana = scoring.days_in_month(mesec)
        nivoi = self.repo.levels_in_month(mesec, scoring.next_month(mesec))
        rezultati = self.repo.results_for_levels(int(korisnik.id), [int(n.id) for n in nivoi.values()])
        items = []
        ukupno = reseno = 0
        for dan in range(1, broj_dana + 1):
            datum = mesec.replace(day=dan)
            velicina, broj_tacaka, _ = game_generator.difficulty(datum)
            nivo = nivoi.get(datum)
            r = rezultati.get(int(nivo.id)) if nivo is not None else None
            bodovi = 0
            if r is not None and r.status == REZULTAT_RESEN:
                stanje = MAPA_NADOKNADJENO if r.nadoknada == "D" else MAPA_RESENO
                bodovi = int(r.bodovi or 0)
                ukupno += bodovi
                reseno += 1
            elif datum == today:
                stanje = MAPA_DANAS
            elif datum < today:
                stanje = MAPA_PROPUSTENO
            else:
                stanje = MAPA_ZAKLJUCANO
            items.append(
                {
                    "redni_broj": dan,
                    "datum": datum,
                    "stanje": stanje,
                    "bodovi": bodovi,
                    "velicina": velicina,
                    "broj_tacaka": broj_tacaka,
                    "moje_vreme_ms": int(r.trajanje_ms) if bodovi and r.trajanje_ms is not None else None,
                    "max_bodova": scoring.game_points(dan, 0, 0, False)["bodovi"],
                }
            )
        pozicija = self._position(korisnik)
        return {
            "mesec": f"{mesec.year:04d}-{mesec.month:02d}",
            "danas": today,
            "broj_dana": broj_dana,
            "reseno": reseno,
            "moji_bodovi": ukupno,
            "niz_dana": self._streak(int(korisnik.id), today),
            "pozicija_prodavnica": pozicija.get("pozicija_prodavnica"),
            "pozicija_kompanija": pozicija.get("pozicija_kompanija"),
            "broj_igraca": pozicija.get("broj_igraca", 0),
            "nivoi": items,
        }

    def _position(self, korisnik: Korisnik) -> dict:
        try:
            return self.leaderboard.my_position(int(korisnik.id), MODUL_IGRA)
        except Exception:  # rang lista nikad ne sme da obori igru
            return {}

    def _check_playable(self, datum: datetime.date, today: datetime.date) -> None:
        if datum > today:
            raise GameLevelLockedError()
        if scoring.month_start(datum) != scoring.month_start(today):
            raise GameLevelExpiredError()

    # ================================================================== start
    def _level_for(self, datum: datetime.date, now: datetime.datetime) -> IgraNivo:
        nivo = self.repo.get_level(datum)
        if nivo is not None:
            return nivo
        podaci, resenje = game_generator.generate(datum)
        return self.repo.add_level(
            IgraNivo(
                datum=datum,
                velicina=podaci["velicina"],
                podaci=json.dumps(podaci, separators=(",", ":")),
                resenje=json.dumps([list(c) for c in resenje], separators=(",", ":")),
                datum_kreiranja=now,
                mesec=scoring.month_start(datum),
                redni_broj=datum.day,
                broj_tacaka=len(podaci["tacke"]),
                broj_zidova=len(podaci["zidovi"]),
            )
        )

    def start(self, korisnik: Korisnik, datum: datetime.date | None = None) -> dict:
        """Pokrece nivo za `datum` (podrazumevano danas). Propusten dan tekuceg meseca moze."""
        self._require_module(korisnik)
        try:
            return self._start(korisnik, datum)
        except IntegrityError:
            # Konkurentno pravljenje nivoa ili prvog reda za korisnika: procitaj postojeci.
            self.db.rollback()
            return self._start(korisnik, datum)

    def _start(self, korisnik: Korisnik, datum: datetime.date | None) -> dict:
        try:
            now = self._now_fn()
            today = now.date()
            datum = datum or today
            self._check_playable(datum, today)
            nivo = self._level_for(datum, now)
            rezultat = self.repo.get_result_for_update(int(nivo.id), int(korisnik.id))
            if rezultat is None:
                rezultat = self.repo.add_result(
                    IgraRezultat(
                        nivo_id=int(nivo.id),
                        korisnik_id=int(korisnik.id),
                        orgjed_sifra=self.repo.primary_orgjed(int(korisnik.id)),
                        status=REZULTAT_U_TOKU,
                        datum_pocetka=now,
                        datum_resenja=None,
                        trajanje_ms=None,
                        broj_pokretanja=1,
                        bodovi=0,
                        bonus_brzina=0,
                        bonus_niz=0,
                        nadoknada="N",
                        mesec=scoring.month_start(datum),
                    )
                )
            elif rezultat.status == REZULTAT_U_TOKU:
                # Nova partija pre resenja: sat krece ispocetka.
                rezultat.datum_pocetka = now
                rezultat.broj_pokretanja = int(rezultat.broj_pokretanja) + 1
            podaci = json.loads(nivo.podaci)
            view = {
                "datum": datum,
                "velicina": int(podaci["velicina"]),
                "tacke": podaci["tacke"],
                "zidovi": podaci["zidovi"],
                "status": STATUS_RESENO if rezultat.status == REZULTAT_RESEN else STATUS_U_TOKU,
                "redni_broj": datum.day,
                "nadoknada": datum < today,
            }
            self.db.commit()
            return view
        except IntegrityError:
            raise
        except Exception:
            self.db.rollback()
            raise

    # ================================================================ resenje
    def submit(self, korisnik: Korisnik, datum: datetime.date, putanja: list) -> dict:
        self._require_module(korisnik)
        try:
            now = self._now_fn()
            today = now.date()
            self._check_playable(datum, today)
            nivo = self.repo.get_level(datum)
            rezultat = self.repo.get_result_for_update(int(nivo.id), int(korisnik.id)) if nivo else None
            if nivo is None or rezultat is None:
                raise GameNotStartedError()
            if not game_generator.is_valid_solution(json.loads(nivo.podaci), putanja):
                raise GameInvalidPathError()
            prvo = rezultat.status == REZULTAT_U_TOKU
            poeni = None
            if prvo:
                nadoknada = datum < today
                rezultat.status = REZULTAT_RESEN
                rezultat.datum_resenja = now
                rezultat.trajanje_ms = max(0, int((now - rezultat.datum_pocetka).total_seconds() * 1000))
                rezultat.nadoknada = "D" if nadoknada else "N"
                rezultat.mesec = scoring.month_start(datum)
                self.db.flush()
                niz = 0 if nadoknada else self._streak(int(korisnik.id), today)
                poeni = scoring.game_points(int(nivo.redni_broj or datum.day), int(rezultat.trajanje_ms), niz, nadoknada)
                rezultat.bodovi = poeni["bodovi"]
                rezultat.bonus_brzina = poeni["bonus_brzina"]
                rezultat.bonus_niz = poeni["bonus_niz"]
                self.db.flush()
                self._award_badges(korisnik, rezultat, today, niz)
            view = self._summary(korisnik, datum, nivo, rezultat)
            view["niz_dana"] = self._streak(int(korisnik.id), today)
            view["prvo_resenje"] = prvo
            view["osnovni_bodovi"] = poeni["osnovni"] if poeni else None
            view["bonus_brzina"] = int(rezultat.bonus_brzina or 0)
            view["bonus_niz"] = int(rezultat.bonus_niz or 0)
            pozicija = self._position(korisnik)
            view["mesecni_bodovi"] = pozicija.get("bodovi")
            view["pozicija_prodavnica"] = pozicija.get("pozicija_prodavnica")
            view["pozicija_kompanija"] = pozicija.get("pozicija_kompanija")
            self.db.commit()
            return view
        except Exception:
            self.db.rollback()
            raise

    def _award_badges(self, korisnik: Korisnik, rezultat: IgraRezultat, today: datetime.date, niz: int) -> None:
        mesec = rezultat.mesec
        try:
            if niz >= 7:
                self.leaderboard.award(int(korisnik.id), DOSTIGNUCE_NIZ_7, MODUL_IGRA, scoring.month_start(today))
            if niz >= 30:
                self.leaderboard.award(int(korisnik.id), DOSTIGNUCE_NIZ_30, MODUL_IGRA, scoring.month_start(today))
            if self.repo.solved_count_in_month(int(korisnik.id), mesec) >= scoring.days_in_month(mesec):
                self.leaderboard.award(int(korisnik.id), DOSTIGNUCE_SVI_NIVOI_MESECA, MODUL_IGRA, mesec)
        except Exception:  # bedz nikad ne sme da obori resenje nivoa
            logging.getLogger("puls.game").exception("Dodela bedza za igru nije uspela.")
