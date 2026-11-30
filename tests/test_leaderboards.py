"""MESECNE RANG LISTE: bodovi, rangiranje, sakrivanje, iskljucenje, zakljucavanje meseca,
pehari i bedzevi, push tekst, admin API, SQL skripta 015 i Oracle upiti."""

import datetime
import itertools
import pathlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import oracle

from app.api.v1 import leaderboards as lb_mod
from app.core.exceptions import (
    LeaderboardInvalidMonthError,
    LeaderboardNotAvailableError,
    LeaderboardUserNotFoundError,
)
from app.dependencies.auth import get_current_ready_user
from app.dependencies.portal_auth import require_portal_admin_or_hr
from app.main import app
from app.models.rang_lista import Dostignuce, RangListaKorisnik
from app.repositories.leaderboard_repository import LeaderboardRepository
from app.services import scoring
from app.services.home_summary_service import HomeSummaryService
from app.services.leaderboard_service import LeaderboardService
from app.services.system_notification_service import achievement_content
from tests.fakes import make_korisnik

DEC = datetime.date(2026, 12, 1)
NOW = datetime.datetime(2026, 12, 15, 10, 0)
SQL_015 = pathlib.Path(__file__).resolve().parents[1] / "sql" / "015_rang_liste_module.sql"
_ids = itertools.count(5000)


# ================================================================ fake-ovi
class FakeDb:
    def __init__(self):
        self.committed = 0
        self.rolled_back = 0

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def flush(self):
        pass


class FakeModules:
    def __init__(self, enabled=("IGRA", "KVIZ")):
        self.enabled = set(enabled)

    def is_enabled(self, korisnik, kod):
        return kod in self.enabled

    def enabled_modules(self, korisnik):
        return {k: k in self.enabled for k in ("POGODNOSTI", "PITAJ_HR", "KVIZ", "IGRA", "ZAHVALNICE")}


class FakeEvents:
    def __init__(self):
        self.events = []

    def enqueue_if_absent(self, kljuc, tip, resurs_id, vrednost, now):
        if any(e[0] == kljuc for e in self.events):
            return False
        self.events.append((kljuc, tip, resurs_id))
        return True


class FakeAudit:
    def __init__(self):
        self.entries = []

    def log(self, akcija, **kw):
        self.entries.append((akcija, kw))


class FakeRepo:
    """totals: {(modul, mesec): [(korisnik_id, bodovi, broj, vreme_ms, orgjed)]}"""

    def __init__(self):
        self.totals = {}
        self.users = {}
        self.settings = {}
        self.locked = []
        self.prize_rows = []
        self.achievement_rows = []
        self.orgjed = {}
        self.names = {"318": "Gomex 318 Zrenjanin", "401": "Gomex 401 Novi Sad"}

    # zbirovi
    def month_totals(self, modul, mesec):
        return list(self.totals.get((modul, mesec), []))

    # korisnici
    def users_by_ids(self, ids):
        return {i: self.users[i] for i in ids if i in self.users}

    def users_by_platni_broj(self, pb):
        return next((u for u in self.users.values() if u.platni_broj == pb), None)

    def primary_orgjed(self, korisnik_id):
        return self.orgjed.get(korisnik_id)

    def orgjed_names(self, sifre):
        return {s: self.names[s] for s in sifre if s in self.names}

    # podesavanja
    def settings_for(self, ids=None):
        if ids is None:
            return dict(self.settings)
        return {i: s for i, s in self.settings.items() if i in ids}

    def excluded_ids(self):
        return {i for i, s in self.settings.items() if s.iskljucen == "D"}

    def get_setting(self, korisnik_id):
        return self.settings.get(korisnik_id)

    def add_setting(self, s):
        self.settings[int(s.korisnik_id)] = s
        return s

    # zakljucano
    def locked_rows(self, modul, mesec):
        return sorted(
            (r for r in self.locked if r.modul == modul and r.mesec == mesec), key=lambda r: r.pozicija_kompanija
        )

    def is_locked(self, modul, mesec):
        return any(r.modul == modul and r.mesec == mesec for r in self.locked)

    def add_locked(self, rows):
        self.locked.extend(rows)

    # nagrade
    def prizes(self, modul, mesec):
        return {int(n.pozicija): n for n in self.prize_rows if n.modul == modul and n.mesec == mesec}

    def add_prize(self, n):
        n.id = next(_ids)
        self.prize_rows.append(n)
        return n

    def delete_prize(self, n):
        self.prize_rows.remove(n)

    # dostignuca
    def get_achievement(self, korisnik_id, sifra, modul, mesec):
        return next(
            (
                d
                for d in self.achievement_rows
                if (d.korisnik_id, d.sifra, d.modul, d.mesec) == (korisnik_id, sifra, modul, mesec)
            ),
            None,
        )

    def get_achievement_by_id(self, i):
        return next((d for d in self.achievement_rows if d.id == i), None)

    def add_achievement(self, d):
        d.id = next(_ids)
        self.achievement_rows.append(d)
        return d

    def achievements(self, korisnik_id, godina):
        return [d for d in self.achievement_rows if d.korisnik_id == korisnik_id and d.godina == godina]

    def achievement_years(self, korisnik_id):
        return sorted({d.godina for d in self.achievement_rows if d.korisnik_id == korisnik_id}, reverse=True)


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


def _user(i, ime="Ime", prezime=None):
    return make_korisnik(
        id=i, platni_broj=f"P{i}", ime=ime, prezime=prezime or f"Prezime{i}",
        obavezna_promena_lozinke="N", telefon_potvrdjen="D",
    )


def _world():
    """8 igraca: 5 u 318, 3 u 401; korisnik 10 je u 318."""
    repo = FakeRepo()
    rows = [
        (10, 900, 9, 300_000, "318"),
        (11, 1200, 12, 400_000, "318"),
        (12, 900, 9, 200_000, "318"),  # isti bodovi kao 10, brze -> ispred
        (13, 500, 5, 100_000, "318"),
        (14, 100, 1, 50_000, "318"),
        (20, 1500, 14, 500_000, "401"),
        (21, 300, 3, 90_000, "401"),
        (22, 200, 2, 80_000, "401"),
        (30, 0, 0, 0, "500"),  # bez ucesca se ne racuna
    ]
    repo.totals[("IGRA", DEC)] = rows
    for r in rows:
        repo.users[r[0]] = _user(r[0], ime=f"Ime{r[0]}")
        repo.orgjed[r[0]] = r[4]
    return repo


def _service(repo=None, clock=None, modules=None, events=None, audit=None):
    return LeaderboardService(
        FakeDb(),
        repository=repo or _world(),
        module_access=modules or FakeModules(),
        event_repository=events or FakeEvents(),
        audit_service=audit or FakeAudit(),
        now_fn=clock or Clock(),
    )


# ================================================================ bodovi
def test_game_points_formula():
    assert scoring.game_speed_bonus(10_000) == 50
    assert scoring.game_speed_bonus(30_000) == 50
    assert scoring.game_speed_bonus(165_000) == 25
    assert scoring.game_speed_bonus(300_000) == 0
    assert scoring.game_speed_bonus(900_000) == 0
    assert scoring.game_points(1, 20_000, 1, False) == {"osnovni": 55, "bonus_brzina": 50, "bonus_niz": 10, "bodovi": 115}
    assert scoring.game_points(31, 400_000, 12, False)["bonus_niz"] == 70  # najvise +70
    assert scoring.game_points(31, 20_000, 7, False)["bodovi"] == 205 + 50 + 70
    # nadoknada: pola od osnovnih i brzine, bez niza
    assert scoring.game_points(10, 20_000, 5, True) == {"osnovni": 50, "bonus_brzina": 25, "bonus_niz": 0, "bodovi": 75}


def test_quiz_points_formula():
    assert scoring.quiz_points(5, 42) == {"osnovni": 500, "bonus_brzina": 42, "bodovi": 542}
    assert scoring.quiz_points(0, 60) == {"osnovni": 0, "bonus_brzina": 0, "bodovi": 0}
    assert scoring.quiz_points(3, -5)["bonus_brzina"] == 0


def test_month_helpers():
    assert scoring.next_month(datetime.date(2026, 12, 1)) == datetime.date(2027, 1, 1)
    assert scoring.previous_month(datetime.date(2027, 1, 1)) == datetime.date(2026, 12, 1)
    assert scoring.days_in_month(datetime.date(2027, 2, 1)) == 28
    assert scoring.days_in_month(datetime.date(2028, 2, 1)) == 29
    assert scoring.month_start(datetime.datetime(2026, 12, 31, 23, 59)) == DEC


# ================================================================ rangiranje
def test_ranking_order_ties_by_time_and_store_positions():
    svc = _service()
    rows = svc.ranking("IGRA", DEC)
    assert [r["korisnik_id"] for r in rows] == [20, 11, 12, 10, 13, 21, 22, 14]
    by = {r["korisnik_id"]: r for r in rows}
    assert by[12]["pozicija"] == 3 and by[10]["pozicija"] == 4  # isti bodovi, manje vreme ispred
    assert by[11]["pozicija_orgjed"] == 1 and by[10]["pozicija_orgjed"] == 3 and by[20]["pozicija_orgjed"] == 1
    assert 30 not in by
    # pre prvog meseca nema rang liste
    assert svc.ranking("IGRA", datetime.date(2026, 11, 1)) == []


def test_store_view_needs_three_players():
    stores = LeaderboardService.store_ranking(_service().ranking("IGRA", DEC))
    assert [(s["orgjed_sifra"], s["broj_igraca"], s["prosek_bodova"]) for s in stores] == [
        ("401", 3, 667),
        ("318", 5, 720),
    ][::-1]


def test_leaderboard_views_for_my_store_company_and_stores():
    repo = _world()
    svc = _service(repo)
    me = repo.users[10]
    out = svc.leaderboard(me, "IGRA", None, "PRODAVNICA")
    assert out["mesec"] == "2026-12" and out["tekuci"] is True and out["zakljucano"] is False
    assert out["preostalo_dana"] == 17 and out["broj_igraca"] == 8
    assert [e["pozicija"] for e in out["stavke"]] == [1, 2, 3, 4, 5]
    assert [e["ja"] for e in out["stavke"]] == [False, False, True, False, False]
    assert out["moje"] == {
        "pozicija_kompanija": 4, "pozicija_prodavnica": 3, "bodovi": 900, "broj_ucesca": 9,
        "broj_u_prodavnici": 5, "orgjed_naziv": "Gomex 318 Zrenjanin", "sakriven": False,
    }
    assert out["stavke"][2]["ime"] == "Ime10 Prezime10" and out["prodavnice"] == []

    firm = svc.leaderboard(me, "IGRA", "2026-12", "kompanija".upper())
    assert [e["pozicija"] for e in firm["stavke"]] == list(range(1, 9))
    assert firm["stavke"][0]["orgjed_naziv"] == "Gomex 401 Novi Sad"

    stores = svc.leaderboard(me, "IGRA", None, "PRODAVNICE")
    assert stores["stavke"] == []
    assert [(s["pozicija"], s["naziv"], s["moja"]) for s in stores["prodavnice"]] == [
        (1, "Gomex 318 Zrenjanin", True),
        (2, "Gomex 401 Novi Sad", False),
    ]
    assert stores["moja_prodavnica"] == {"pozicija": 1, "prosek_bodova": 720, "broj_igraca": 5, "ukupno_prodavnica": 2}


def test_player_without_points_sees_own_store_and_no_position():
    repo = _world()
    repo.users[40] = _user(40)
    repo.orgjed[40] = "401"
    out = _service(repo).leaderboard(repo.users[40], "IGRA", None, "PRODAVNICA")
    assert out["moje"]["pozicija_kompanija"] is None and out["moje"]["bodovi"] == 0
    assert [e["pozicija"] for e in out["stavke"]] == [1, 2, 3] and out["moje"]["broj_u_prodavnici"] == 3


def test_hidden_player_is_shown_as_employee_except_to_self():
    repo = _world()
    svc = _service(repo)
    svc.set_hidden(repo.users[11], True)
    assert svc.get_settings(repo.users[11]) == {"sakriven": True}
    others = svc.leaderboard(repo.users[10], "IGRA", None, "PRODAVNICA")["stavke"]
    assert others[0]["ime"] == "Zaposleni" and others[0]["sakriven"] is True and others[0]["bodovi"] == 1200
    mine = svc.leaderboard(repo.users[11], "IGRA", None, "PRODAVNICA")
    assert mine["stavke"][0]["ime"] == "Ime11 Prezime11" and mine["moje"]["sakriven"] is True
    svc.set_hidden(repo.users[11], False)
    assert svc.leaderboard(repo.users[10], "IGRA", None, "PRODAVNICA")["stavke"][0]["ime"] == "Ime11 Prezime11"


def test_excluded_player_disappears_and_audit_is_written():
    repo, audit = _world(), FakeAudit()
    svc = _service(repo, audit=audit)
    hr = _user(99)
    out = svc.admin_set_excluded(hr, "P20", True, "  Testni nalog ")
    assert out == {"korisnik_id": 20, "platni_broj": "P20", "iskljucen": True, "razlog": "Testni nalog"}
    rows = svc.ranking("IGRA", DEC)
    assert 20 not in {r["korisnik_id"] for r in rows} and rows[0]["korisnik_id"] == 11
    assert [e["platni_broj"] for e in svc.admin_excluded()] == ["P20"]
    assert audit.entries[0][0] == "RANG_LISTA_ISKLJUCENJE" and audit.entries[0][1]["tip_entiteta"] == "RANG_LISTA"
    svc.admin_set_excluded(hr, "P20", False, None)
    assert svc.ranking("IGRA", DEC)[0]["korisnik_id"] == 20 and svc.admin_excluded() == []
    with pytest.raises(LeaderboardUserNotFoundError):
        svc.admin_set_excluded(hr, "NEMA", True, None)


def test_month_validation_and_module_access():
    repo = _world()
    svc = _service(repo)
    me = repo.users[10]
    for bad in ("2027-01", "2026-13", "12-2026", "abc"):
        with pytest.raises(LeaderboardInvalidMonthError):
            svc.leaderboard(me, "IGRA", bad, "PRODAVNICA")
    with pytest.raises(LeaderboardNotAvailableError):
        _service(repo, modules=FakeModules(enabled=("KVIZ",))).leaderboard(me, "IGRA", None, "PRODAVNICA")
    with pytest.raises(LeaderboardNotAvailableError):
        svc.leaderboard(me, "POGODNOSTI", None, "PRODAVNICA")
    assert svc.leaderboard(me, "KVIZ", None, "PRODAVNICA")["broj_igraca"] == 0
    # nepoznat pogled -> moja prodavnica
    assert svc.leaderboard(me, "IGRA", None, "XYZ")["pogled"] == "PRODAVNICA"


def test_my_position_and_home_tile_label():
    repo = _world()
    svc = _service(repo)
    assert svc.my_position(10, "IGRA") == {
        "mesec": "2026-12", "bodovi": 900, "pozicija_kompanija": 4, "pozicija_prodavnica": 3, "broj_igraca": 8,
    }
    assert svc.tile_label(repo.users[10], "IGRA") == "3. u prodavnici"
    assert svc.tile_label(repo.users[10], "KVIZ") is None
    home = HomeSummaryService(FakeModules(), tile_labels={"IGRA": lambda k: svc.tile_label(k, "IGRA"),
                                                           "KVIZ": lambda k: 1 / 0})
    moduli = {m["kod"]: m for m in home.summary(repo.users[10])["moduli"]}
    assert moduli["IGRA"]["oznaka"] == "3. u prodavnici" and moduli["KVIZ"]["oznaka"] is None
    assert moduli["POGODNOSTI"]["oznaka"] is None


# ======================================================== zakljucavanje
def test_lock_previous_month_awards_trophies_and_store_badges_once():
    repo, events = _world(), FakeEvents()
    clock = Clock(datetime.datetime(2027, 1, 1, 0, 4))
    svc = _service(repo, clock=clock, events=events)
    assert svc.lock_due_months() == {"locked": 0, "awarded": 0}  # pre 00:05
    clock.now = datetime.datetime(2027, 1, 1, 0, 6)
    out = svc.lock_due_months()
    assert out["locked"] == 1
    got = {(d.korisnik_id, d.sifra) for d in repo.achievement_rows}
    assert got == {
        (20, "PEHAR_ZLATNI"), (11, "PEHAR_SREBRNI"), (12, "PEHAR_BRONZANI"),
        (11, "PRVI_U_PRODAVNICI"), (20, "PRVI_U_PRODAVNICI"),
    }
    assert out["awarded"] == 5 and len(events.events) == 5
    assert all(e[1] == "ACHIEVEMENT_AWARDED" for e in events.events)
    assert len(repo.locked) == 8 and repo.locked[0].pozicija_kompanija == 1
    # Drugi prolaz ne radi nista; zakljucana lista je konacna i kad se zbirovi promene.
    repo.totals[("IGRA", DEC)].append((50, 99_999, 1, 1, "318"))
    assert svc.lock_due_months() == {"locked": 0, "awarded": 0}
    final = svc.leaderboard(repo.users[10], "IGRA", "2026-12", "KOMPANIJA")
    assert final["zakljucano"] is True and final["tekuci"] is False and final["preostalo_dana"] == 0
    assert [e["pozicija"] for e in final["stavke"]][:3] == [1, 2, 3] and len(final["stavke"]) == 8


def test_lock_skips_months_before_start_and_empty_months():
    repo = FakeRepo()
    svc = _service(repo, clock=Clock(datetime.datetime(2026, 12, 1, 1, 0)))
    assert svc.lock_due_months() == {"locked": 0, "awarded": 0}  # novembar nije bio takmicenje
    svc = _service(repo, clock=Clock(datetime.datetime(2027, 1, 2, 1, 0)))
    assert svc.lock_due_months() == {"locked": 0, "awarded": 0} and repo.locked == []


def test_award_is_idempotent_and_achievements_by_year():
    repo, events = _world(), FakeEvents()
    svc = _service(repo, events=events)
    assert svc.award(10, "NIZ_7", "IGRA", DEC) is not None
    assert svc.award(10, "NIZ_7", "IGRA", DEC) is None
    svc.award(10, "SVE_TACNO", "KVIZ", DEC)
    out = svc.achievements(repo.users[10], None)
    assert out["godina"] == 2026 and out["ukupno"] == 2 and out["godine"] == [2026]
    katalog = {k["sifra"]: k["broj"] for k in out["katalog"]}
    assert katalog["NIZ_7"] == 1 and katalog["PEHAR_ZLATNI"] == 0 and len(katalog) == 8
    assert {s["naziv"] for s in out["stavke"]} == {"Nedelja bez pauze", "Sve tačno"}
    assert out["stavke"][0]["mesec"] == "2026-12"
    assert svc.achievements(repo.users[10], 2027)["godine"] == [2027, 2026]


def test_achievement_push_text_with_and_without_prize():
    repo = _world()
    svc = _service(repo)
    svc.admin_set_prizes(_user(99), "IGRA", "2026-12", {1: "Vaučer 5.000 din"})
    gold = Dostignuce(id=1, korisnik_id=20, sifra="PEHAR_ZLATNI", modul="IGRA", mesec=DEC, godina=2026,
                      pozicija=1, bodovi=1500, orgjed_sifra="401", datum_dodele=NOW)
    c = achievement_content(repo, gold)
    assert c["naslov"] == "Zlatni pehar!" and c["akcija_tip"] == "ACHIEVEMENT" and c["resurs_id"] == 1
    assert "Decembar: 1. mesto u kompaniji na Gomex putanji" in c["kratak_tekst"]
    assert c["sadrzaj"].endswith("Nagrada: Vaučer 5.000 din")
    silver = Dostignuce(id=2, korisnik_id=11, sifra="PEHAR_SREBRNI", modul="KVIZ", mesec=DEC, godina=2026,
                        pozicija=2, bodovi=1200, orgjed_sifra="318", datum_dodele=NOW)
    assert "Nagrada" not in achievement_content(repo, silver)["sadrzaj"]
    store = Dostignuce(id=3, korisnik_id=11, sifra="PRVI_U_PRODAVNICI", modul="IGRA", mesec=DEC, godina=2026,
                       pozicija=1, bodovi=1200, orgjed_sifra="318", datum_dodele=NOW)
    assert "(Gomex 318 Zrenjanin)" in achievement_content(repo, store)["kratak_tekst"]
    badge = Dostignuce(id=4, korisnik_id=11, sifra="NIZ_7", modul="IGRA", mesec=DEC, godina=2026,
                       pozicija=None, bodovi=None, orgjed_sifra=None, datum_dodele=NOW)
    assert achievement_content(repo, badge)["naslov"] == "Novi bedž: Nedelja bez pauze"


# ================================================================= admin
def test_admin_prizes_create_update_delete_and_future_month():
    repo, audit = _world(), FakeAudit()
    svc = _service(repo, audit=audit)
    hr = _user(99)
    out = svc.admin_set_prizes(hr, "KVIZ", "2027-02", {1: " Vaučer ", 2: "Majica", 3: ""})
    assert out == {"modul": "KVIZ", "mesec": "2027-02", "nagrade": [
        {"pozicija": 1, "opis": "Vaučer"}, {"pozicija": 2, "opis": "Majica"}, {"pozicija": 3, "opis": None}]}
    out = svc.admin_set_prizes(hr, "KVIZ", "2027-02", {1: "Vaučer 10.000 din", 2: None})
    assert [n["opis"] for n in out["nagrade"]] == ["Vaučer 10.000 din", None, None]
    assert len(repo.prize_rows) == 1 and audit.entries[-1][0] == "RANG_LISTA_NAGRADE"
    with pytest.raises(LeaderboardInvalidMonthError):
        svc.admin_set_prizes(hr, "KVIZ", "2027/02", {1: "x"})
    with pytest.raises(LeaderboardNotAvailableError):
        svc.admin_prizes("ZAHVALNICE", None)


def test_admin_leaderboard_shows_hidden_players_with_payroll_numbers():
    repo = _world()
    repo.settings[11] = RangListaKorisnik(korisnik_id=11, sakriven="D", iskljucen="N", razlog=None,
                                          izmenio_platni_broj="P11", datum_izmene=NOW)
    out = _service(repo).admin_leaderboard("IGRA", None)
    second = out["stavke"][1]
    assert second["ime"] == "Ime11 Prezime11" and second["platni_broj"] == "P11" and second["sakriven"] is True
    assert second["pozicija_prodavnica"] == 1 and second["ukupno_vreme_ms"] == 400_000


# ================================================================ HTTP
@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_http_app_and_admin_endpoints(client):
    repo = _world()
    svc = _service(repo)
    app.dependency_overrides[lb_mod.get_leaderboard_service] = lambda: svc
    assert client.get("/api/v1/leaderboards/IGRA").status_code == 401
    app.dependency_overrides[get_current_ready_user] = lambda: repo.users[10]

    r = client.get("/api/v1/leaderboards/igra", params={"pogled": "kompanija"})
    assert r.status_code == 200 and r.json()["pogled"] == "KOMPANIJA" and len(r.json()["stavke"]) == 8
    r = client.get("/api/v1/leaderboards/IGRA", params={"mesec": "2027-05"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "LEADERBOARD_INVALID_MONTH"
    r = client.get("/api/v1/leaderboards/POGODNOSTI")
    assert r.status_code == 404 and r.json()["error"]["code"] == "LEADERBOARD_NOT_AVAILABLE"
    assert client.put("/api/v1/leaderboards/settings", json={"sakriven": True}).json() == {"sakriven": True}
    assert client.get("/api/v1/leaderboards/settings").json() == {"sakriven": True}
    a = client.get("/api/v1/achievements").json()
    assert a["godina"] == 2026 and len(a["katalog"]) == 8

    assert client.get("/api/v1/admin/leaderboards/IGRA").status_code in (401, 403)
    app.dependency_overrides[require_portal_admin_or_hr] = lambda: _user(99)
    r = client.put("/api/v1/admin/leaderboards/IGRA/prizes", params={"mesec": "2026-12"},
                   json={"nagrade": [{"pozicija": 1, "opis": "Vaučer"}]})
    assert r.status_code == 200 and r.json()["nagrade"][0]["opis"] == "Vaučer"
    bad = client.put("/api/v1/admin/leaderboards/IGRA/prizes", params={"mesec": "2026-12"},
                     json={"nagrade": [{"pozicija": 4, "opis": "x"}]})
    assert bad.status_code == 422
    full = client.get("/api/v1/admin/leaderboards/IGRA").json()
    assert full["stavke"][0]["platni_broj"] == "P20" and full["nagrade"] == [{"pozicija": 1, "opis": "Vaučer"}]
    r = client.put("/api/v1/admin/leaderboards/excluded", json={"platni_broj": "P20", "iskljucen": True})
    assert r.status_code == 200 and client.get("/api/v1/admin/leaderboards/excluded").json()[0]["platni_broj"] == "P20"
    r = client.put("/api/v1/admin/leaderboards/excluded", json={"platni_broj": "NEMA", "iskljucen": True})
    assert r.status_code == 404 and r.json()["error"]["code"] == "LEADERBOARD_USER_NOT_FOUND"

    paths = app.openapi()["paths"]
    for p in ("/api/v1/leaderboards/{modul}", "/api/v1/leaderboards/settings", "/api/v1/achievements",
              "/api/v1/admin/leaderboards/{modul}", "/api/v1/admin/leaderboards/{modul}/prizes",
              "/api/v1/admin/leaderboards/excluded", "/api/v1/game/month",
              "/api/v1/game/levels/{datum}/start", "/api/v1/game/levels/{datum}/result"):
        assert p in paths


# ================================================================ SQL i Oracle
def test_sql_015_is_additive_and_complete():
    sql = SQL_015.read_text(encoding="utf-8")
    code = "\n".join(line.split("--", 1)[0] for line in sql.splitlines()).upper()
    for forbidden in ("DROP TABLE", "DELETE FROM", "TRUNCATE", "HR.UGOVOR", "IIS.", "UPDATE "):
        assert forbidden not in code
    for obj in ("PULS_RANG_LISTE", "PULS_RANG_LISTA_KORISNICI", "PULS_RANG_NAGRADE", "PULS_DOSTIGNUCA"):
        assert f"CREATE TABLE {obj}" in code
    for col in ("REDNI_BROJ", "BROJ_TACAKA", "BROJ_ZIDOVA", "BONUS_BRZINA", "BONUS_NIZ", "NADOKNADA", "MESEC"):
        assert col in code
    for v in ("'ACHIEVEMENT'", "'ACHIEVEMENT_AWARDED'", "'PEHAR_ZLATNI'", "'PRVI_U_PRODAVNICI'", "'SVE_TACNO'"):
        assert v in code
    # svi postojeci tipovi akcija i dogadjaja ostaju u novim proverama
    for v in ("'NONE'", "'SURVEY'", "'IDEA'", "'URL'", "'IDEA_CYCLE'", "'QUIZ'", "'GAME'", "'KUDOS'",
              "'HR_QUESTION'", "'BENEFIT'", "'QUIZ_ACTIVATED'", "'KUDOS_RECEIVED'", "'HR_QUESTION_ANSWERED'"):
        assert v in code
    # srpski nazivi bez dijakritike, velika slova
    assert not any(ch in code for ch in "ČĆŠŽĐ")
    assert code.rstrip().endswith("COMMIT;")


class _Result:
    def all(self):
        return []

    def scalars(self):
        return self

    def first(self):
        return None

    def scalar(self):
        return 0


class _CompileDb:
    def __init__(self):
        self.sql: list[str] = []

    def execute(self, stmt):
        self.sql.append(str(stmt.compile(dialect=oracle.dialect())).upper())
        return _Result()

    def get(self, *a):
        return None


def test_leaderboard_repository_compiles_for_oracle():
    db = _CompileDb()
    repo = LeaderboardRepository(db)
    repo.month_totals("IGRA", DEC)
    repo.month_totals("KVIZ", DEC)
    repo.users_by_ids({1, 2})
    repo.users_by_platni_broj("P1")
    repo.primary_orgjed(1)
    repo.orgjed_names({"318"})
    repo.settings_for(None)
    repo.settings_for({1})
    repo.excluded_ids()
    repo.locked_rows("IGRA", DEC)
    repo.is_locked("IGRA", DEC)
    repo.prizes("IGRA", DEC)
    repo.get_achievement(1, "NIZ_7", "IGRA", DEC)
    repo.achievements(1, 2026)
    repo.achievement_years(1)
    joined = "\n".join(db.sql)
    for t in ("PULS_IGRA_REZULTATI", "PULS_KVIZ_POKUSAJI", "PULS_RANG_LISTE", "PULS_RANG_LISTA_KORISNICI",
              "PULS_RANG_NAGRADE", "PULS_DOSTIGNUCA"):
        assert t in joined
    assert "LIMIT" not in joined
