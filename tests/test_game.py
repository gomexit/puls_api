"""GOMEX PUTANJA: generator, servis, HTTP, SQL skripta 012 i Oracle upiti."""

import datetime
import itertools
import json
import pathlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import oracle

from app.api.v1 import game as game_mod
from app.api.v1 import home as home_mod
from app.core.exceptions import (
    GameInvalidPathError,
    GameLevelExpiredError,
    GameLevelLockedError,
    GameNotAvailableError,
    GameNotStartedError,
)
from app.dependencies.auth import get_current_ready_user
from app.main import app
from app.models.igra import REZULTAT_RESEN, IgraNivo, IgraRezultat
from app.repositories.game_repository import GameRepository
from app.services import game_generator as gen
from app.services.game_service import GameService
from app.services.home_summary_service import HomeSummaryService
from tests.fakes import make_korisnik

NOW = datetime.datetime(2026, 11, 26, 9, 0, 0)  # cetvrtak -> 7x7
SQL_012 = pathlib.Path(__file__).resolve().parents[1] / "sql" / "012_igra_module.sql"
_ids = itertools.count(9000)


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
    def __init__(self, enabled=True):
        self.enabled = enabled

    def is_enabled(self, korisnik, kod):
        return self.enabled and kod == "IGRA"

    def enabled_modules(self, korisnik):
        return {"POGODNOSTI": False, "PITAJ_HR": False, "KVIZ": False, "IGRA": self.enabled, "ZAHVALNICE": False}


class FakeGameRepo:
    def __init__(self):
        self.levels: dict[datetime.date, IgraNivo] = {}
        self.results: list[IgraRezultat] = []
        self.orgjed = {}

    def get_level(self, datum):
        return self.levels.get(datum)

    def add_level(self, nivo):
        nivo.id = next(_ids)
        self.levels[nivo.datum] = nivo
        return nivo

    def get_result(self, nivo_id, korisnik_id):
        return next((r for r in self.results if r.nivo_id == nivo_id and r.korisnik_id == korisnik_id), None)

    get_result_for_update = get_result

    def add_result(self, r):
        r.id = next(_ids)
        self.results.append(r)
        return r

    def primary_orgjed(self, korisnik_id):
        return self.orgjed.get(korisnik_id, "318")

    def orgjed_average(self, nivo_id, orgjed):
        done = [r for r in self.results if r.nivo_id == nivo_id and r.orgjed_sifra == orgjed and r.status == REZULTAT_RESEN]
        if not done:
            return 0, None
        return len(done), sum(int(r.trajanje_ms) for r in done) / len(done)

    def solved_dates(self, korisnik_id, since):
        by_id = {int(n.id): d for d, n in self.levels.items()}
        return {
            by_id[r.nivo_id]
            for r in self.results
            if r.korisnik_id == korisnik_id
            and r.status == REZULTAT_RESEN
            and r.nadoknada == "N"
            and by_id[r.nivo_id] >= since
        }

    def levels_in_month(self, mesec, do):
        return {d: n for d, n in self.levels.items() if mesec <= d < do}

    def results_for_levels(self, korisnik_id, nivo_ids):
        return {r.nivo_id: r for r in self.results if r.korisnik_id == korisnik_id and r.nivo_id in set(nivo_ids)}

    def solved_count_in_month(self, korisnik_id, mesec):
        return sum(1 for r in self.results if r.korisnik_id == korisnik_id and r.mesec == mesec and r.status == REZULTAT_RESEN)


class FakeLeaderboard:
    """Rang lista nad rezultatima iz FakeGameRepo (samo ono sto igra koristi)."""

    def __init__(self, repo):
        self.repo = repo
        self.awarded = []

    def my_position(self, korisnik_id, modul, mesec=None):
        totals = {}
        for r in self.repo.results:
            if r.status == REZULTAT_RESEN:
                totals[r.korisnik_id] = totals.get(r.korisnik_id, 0) + int(r.bodovi)
        order = sorted(totals, key=lambda k: -totals[k])
        if korisnik_id not in totals:
            return {"bodovi": 0, "pozicija_kompanija": None, "pozicija_prodavnica": None, "broj_igraca": len(order)}
        poz = order.index(korisnik_id) + 1
        return {"bodovi": totals[korisnik_id], "pozicija_kompanija": poz, "pozicija_prodavnica": poz, "broj_igraca": len(order)}

    def award(self, korisnik_id, sifra, modul, mesec, **kw):
        key = (korisnik_id, sifra, modul, mesec)
        if key not in self.awarded:
            self.awarded.append(key)


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


def _service(repo=None, enabled=True, clock=None, leaderboard=None):
    repo = repo or FakeGameRepo()
    return GameService(
        db=FakeDb(),
        repository=repo,
        module_access=FakeModules(enabled),
        now_fn=clock or Clock(),
        leaderboard=leaderboard or FakeLeaderboard(repo),
    )


def _user(id=10):
    return make_korisnik(id=id, platni_broj=f"E{id}", obavezna_promena_lozinke="N", telefon_potvrdjen="D")


def _solution(repo, datum):
    return json.loads(repo.levels[datum].resenje)


def _solve(svc, repo, user, clock, seconds):
    svc.start(user)
    clock.now += datetime.timedelta(seconds=seconds)
    out = svc.submit(user, clock.now.date(), _solution(repo, clock.now.date()))
    return out


# ================================================================ generator
def test_generator_is_deterministic_valid_and_harder_each_day_of_month():
    start = datetime.date(2026, 12, 1)
    sizes, levels = [], []
    for k in range(31):
        d = start + datetime.timedelta(days=k)
        podaci, resenje = gen.generate(d)
        assert gen.generate(d) == (podaci, resenje)
        assert gen.is_valid_solution(podaci, resenje)
        n = podaci["velicina"]
        assert len(podaci["tacke"]) == gen.difficulty(d)[1]
        assert len({tuple(t) for t in podaci["tacke"]}) == len(podaci["tacke"])
        assert podaci["tacke"][0] == list(resenje[0]) and podaci["tacke"][-1] == list(resenje[-1])
        for z in podaci["zidovi"]:
            assert abs(z[0] - z[2]) + abs(z[1] - z[3]) == 1 and all(0 <= v < n for v in z)
        sizes.append(n)
        levels.append(gen.difficulty(d))
    # Tabla raste svake nedelje (5x5 -> 9x9), a u nedelji rastu tacke i zidovi.
    assert sizes == [5] * 7 + [6] * 7 + [7] * 7 + [8] * 7 + [9] * 3
    assert levels[0] == (5, 4, 2) and levels[-1] == (9, 12, 16)
    for a, b in zip(levels, levels[1:]):
        assert b[0] > a[0] or (b[0] == a[0] and b[1] >= a[1] and b[2] >= a[2])
    assert gen.generate(start)[0] != gen.generate(datetime.date(2027, 1, 1))[0]
    # Februar: 28. dan je najtezi u mesecu, i dalje 8x8.
    assert gen.difficulty(datetime.date(2027, 2, 28))[0] == 8


def test_validator_rejects_bad_paths():
    podaci, resenje = gen.generate(datetime.date(2026, 11, 26))
    path = [list(c) for c in resenje]
    assert gen.is_valid_solution(podaci, path)
    assert not gen.is_valid_solution(podaci, path[:-1])  # nije proslo sva polja
    assert not gen.is_valid_solution(podaci, path[::-1])  # pocinje od kase
    assert not gen.is_valid_solution(podaci, path[:-1] + [path[0]])  # ponovljeno polje
    skok = path[:]
    skok[1], skok[2] = skok[2], skok[1]
    assert not gen.is_valid_solution(podaci, skok)
    assert not gen.is_valid_solution(podaci, [[0, 0]] * 49)
    assert not gen.is_valid_solution(podaci, [["a", 1]])
    # Zid preko poteza resenja: ista putanja vise ne vazi.
    a, b = path[3], path[4]
    with_wall = dict(podaci, zidovi=[*podaci["zidovi"], [*a, *b]])
    assert not gen.is_valid_solution(with_wall, path)


# ================================================================ servis
def test_daily_without_level_and_module_off():
    svc = _service()
    out = svc.daily(_user())
    assert out["status"] == "NIJE_POCETO" and out["velicina"] == 8 and out["broj_tacaka"] == 10
    assert out["redni_broj"] == 26 and out["bodovi"] == 0
    assert out["niz_dana"] == 0 and out["prosek_orgjed_ms"] is None
    with pytest.raises(GameNotAvailableError):
        _service(enabled=False).daily(_user())
    with pytest.raises(GameNotAvailableError):
        _service(enabled=False).start(_user())


def test_start_creates_level_once_and_hides_solution():
    repo = FakeGameRepo()
    svc = _service(repo)
    level = svc.start(_user())
    assert level["status"] == "U_TOKU" and level["velicina"] == 8 and level["redni_broj"] == 26
    assert "resenje" not in level and len(level["tacke"]) == 10 and level["nadoknada"] is False
    nivo = repo.levels[NOW.date()]
    assert nivo.mesec == datetime.date(2026, 11, 1) and nivo.redni_broj == 26 and nivo.broj_tacaka == 10
    svc.start(_user(11))
    assert len(repo.levels) == 1
    assert repo.get_result(int(repo.levels[NOW.date()].id), 10).broj_pokretanja == 1


def test_server_timed_first_solution_counts_and_restart_resets_clock():
    repo, clock = FakeGameRepo(), Clock()
    svc = _service(repo, clock=clock)
    user = _user()
    svc.start(user)
    clock.now += datetime.timedelta(seconds=300)
    svc.start(user)  # nova partija - sat ispocetka
    clock.now += datetime.timedelta(seconds=42)
    out = svc.submit(user, NOW.date(), _solution(repo, NOW.date()))
    assert out["prvo_resenje"] is True and out["status"] == "RESENO" and out["moje_vreme_ms"] == 42000
    assert out["niz_dana"] == 1
    # 50 + 5 x 26 = 180, brzina 42 s -> 48, niz 1 dan -> 10
    assert (out["osnovni_bodovi"], out["bonus_brzina"], out["bonus_niz"], out["bodovi"]) == (180, 48, 10, 238)
    assert out["mesecni_bodovi"] == 238 and out["pozicija_prodavnica"] == 1 and out["nadoknada"] is False
    r = repo.results[0]
    assert r.broj_pokretanja == 2 and r.bodovi == 238 and r.nadoknada == "N" and r.mesec == datetime.date(2026, 11, 1)

    level = svc.start(user)  # ponovna igra posle resenja
    assert level["status"] == "RESENO"
    clock.now += datetime.timedelta(seconds=5)
    again = svc.submit(user, NOW.date(), _solution(repo, NOW.date()))
    assert again["prvo_resenje"] is False and again["moje_vreme_ms"] == 42000 and again["bodovi"] == 238
    assert svc.badge_count(user) == 0


def test_submit_errors():
    repo, clock = FakeGameRepo(), Clock()
    svc = _service(repo, clock=clock)
    user = _user()
    with pytest.raises(GameNotStartedError):
        svc.submit(user, NOW.date(), [[0, 0]])
    svc.start(user)
    with pytest.raises(GameInvalidPathError):
        svc.submit(user, NOW.date(), [[0, 0]])
    with pytest.raises(GameNotStartedError):  # jucerasnji nivo nije pokrenut
        svc.submit(user, NOW.date() - datetime.timedelta(days=1), _solution(repo, NOW.date()))
    with pytest.raises(GameLevelLockedError):  # sutrasnji nivo je zakljucan
        svc.start(user, NOW.date() + datetime.timedelta(days=1))
    with pytest.raises(GameLevelExpiredError):  # prosli mesec se vise ne igra
        svc.start(user, datetime.date(2026, 10, 31))
    clock.now = datetime.datetime(2026, 12, 1, 0, 1)  # prosao kraj meseca tokom igre
    with pytest.raises(GameLevelExpiredError):
        svc.submit(user, NOW.date(), _solution(repo, NOW.date()))
    assert repo.results[0].status == "U_TOKU"


def test_missed_day_gives_half_points_without_streak():
    repo, clock = FakeGameRepo(), Clock()
    svc = _service(repo, clock=clock)
    user = _user()
    late = datetime.date(2026, 11, 3)
    level = svc.start(user, late)
    assert level["nadoknada"] is True and level["redni_broj"] == 3
    clock.now += datetime.timedelta(seconds=20)
    out = svc.submit(user, late, _solution(repo, late))
    # (50 + 15) // 2 = 32, brzina 50 // 2 = 25, bez niza
    assert (out["osnovni_bodovi"], out["bonus_brzina"], out["bonus_niz"], out["bodovi"]) == (32, 25, 0, 57)
    assert out["nadoknada"] is True and out["niz_dana"] == 0  # nadoknada ne pravi niz
    assert repo.results[0].nadoknada == "D"


def test_month_map_states_and_badges():
    repo, clock = FakeGameRepo(), Clock(datetime.datetime(2026, 11, 26, 9, 0))
    lb = FakeLeaderboard(repo)
    svc = _service(repo, clock=clock, leaderboard=lb)
    user = _user()
    # 7 dana zaredom (20.-26.) na sam dan -> bedz NIZ_7
    clock.now = datetime.datetime(2026, 11, 20, 9, 0)
    for _ in range(7):
        _solve(svc, repo, user, clock, 20)
        clock.now = clock.now.replace(hour=9, minute=0, second=0) + datetime.timedelta(days=1)
    clock.now = datetime.datetime(2026, 11, 26, 18, 0)
    assert (10, "NIZ_7", "IGRA", datetime.date(2026, 11, 1)) in lb.awarded
    svc.start(user, datetime.date(2026, 11, 2))
    clock.now += datetime.timedelta(seconds=30)
    svc.submit(user, datetime.date(2026, 11, 2), _solution(repo, datetime.date(2026, 11, 2)))
    m = svc.month(user)
    assert m["mesec"] == "2026-11" and m["broj_dana"] == 30 and m["reseno"] == 8 and m["niz_dana"] == 7
    stanja = {n["redni_broj"]: n["stanje"] for n in m["nivoi"]}
    assert stanja[1] == "PROPUSTENO" and stanja[2] == "NADOKNADJENO" and stanja[20] == "RESENO"
    assert stanja[26] == "RESENO" and stanja[27] == "ZAKLJUCANO" and len(m["nivoi"]) == 30
    assert m["moji_bodovi"] == sum(n["bodovi"] for n in m["nivoi"]) and m["pozicija_kompanija"] == 1
    assert m["nivoi"][0]["max_bodova"] == 105 and m["nivoi"][29]["max_bodova"] == 250
    assert all(k[1] != "SVI_NIVOI_MESECA" for k in lb.awarded)


def test_badge_failure_never_breaks_solution():
    class Broken(FakeLeaderboard):
        def award(self, *a, **kw):
            raise RuntimeError("baza")

    repo, clock = FakeGameRepo(), Clock()
    repo.solved_count_in_month = lambda korisnik_id, mesec: 30  # "resio ceo mesec" -> pokusa dodelu bedza
    svc = _service(repo, clock=clock, leaderboard=Broken(repo))
    out = _solve(svc, repo, _user(), clock, 15)
    assert out["prvo_resenje"] is True and repo.results[0].status == REZULTAT_RESEN


def test_store_average_from_three_solutions_and_streak():
    repo, clock = FakeGameRepo(), Clock()
    svc = _service(repo, clock=clock)
    for uid, sec in ((1, 30), (2, 60)):
        _solve(svc, repo, _user(uid), clock, sec)
    out = svc.daily(_user(1))
    assert out["broj_resenih_orgjed"] == 2 and out["prosek_orgjed_ms"] is None
    repo.orgjed[3] = "401"
    _solve(svc, repo, _user(3), clock, 10)  # druga prodavnica se ne racuna
    out = _solve(svc, repo, _user(4), clock, 90)
    assert out["broj_resenih_orgjed"] == 3 and out["prosek_orgjed_ms"] == 60000

    # niz: tri dana zaredom, pa danas jos nije reseno -> i dalje 3
    clock2 = Clock(datetime.datetime(2026, 11, 20, 9, 0))
    repo2 = FakeGameRepo()
    svc2 = _service(repo2, clock=clock2)
    user = _user()
    for _ in range(3):
        _solve(svc2, repo2, user, clock2, 20)
        clock2.now += datetime.timedelta(days=1)
    assert svc2.daily(user)["niz_dana"] == 3
    assert svc2.badge_count(user) == 1
    clock2.now += datetime.timedelta(days=1)  # preskocen dan
    assert svc2.daily(user)["niz_dana"] == 0


# ================================================================ HTTP
@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_http_flow_and_home_badge(client):
    repo, clock = FakeGameRepo(), Clock()
    app.dependency_overrides[game_mod.get_game_service] = lambda: _service(repo, clock=clock)
    app.dependency_overrides[get_current_ready_user] = lambda: _user()
    assert client.get("/api/v1/game/daily").json()["status"] == "NIJE_POCETO"
    level = client.post("/api/v1/game/daily/start").json()
    assert level["datum"] == "2026-11-26" and "resenje" not in level
    bad = client.post("/api/v1/game/daily/result", json={"datum": "2026-11-26", "putanja": [[0, 0]]})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "GAME_INVALID_PATH"
    clock.now += datetime.timedelta(seconds=7)
    ok = client.post("/api/v1/game/daily/result", json={"datum": "2026-11-26", "putanja": _solution(repo, NOW.date())})
    assert ok.status_code == 200 and ok.json()["moje_vreme_ms"] == 7000 and ok.json()["prvo_resenje"] is True

    app.dependency_overrides[home_mod.get_home_summary_service] = lambda: HomeSummaryService(
        FakeModules(), badge_counters={"IGRA": _service(repo, clock=clock).badge_count}
    )
    moduli = {m["kod"]: m for m in client.get("/api/v1/home/summary").json()["moduli"]}
    assert moduli["IGRA"]["aktivan"] is True and moduli["IGRA"]["broj_novih"] == 0


def test_http_requires_bearer_and_module(client):
    assert client.get("/api/v1/game/daily").status_code == 401
    app.dependency_overrides[game_mod.get_game_service] = lambda: _service(enabled=False)
    app.dependency_overrides[get_current_ready_user] = lambda: _user()
    resp = client.post("/api/v1/game/daily/start")
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "GAME_NOT_AVAILABLE"
    paths = app.openapi()["paths"]
    for p in ("/api/v1/game/daily", "/api/v1/game/daily/start", "/api/v1/game/daily/result"):
        assert p in paths


# ================================================================ SQL i Oracle
def test_sql_012_is_additive_and_complete():
    sql = SQL_012.read_text(encoding="utf-8")
    code = "\n".join(line.split("--", 1)[0] for line in sql.splitlines()).upper()
    for forbidden in ("DROP ", "DELETE FROM", "TRUNCATE", "ALTER TABLE", "HR.", "IIS."):
        assert forbidden not in code
    for table in ("PULS_IGRA_NIVOI", "PULS_IGRA_REZULTATI"):
        assert f"CREATE TABLE {table}" in code
    assert "UNIQUE (DATUM)" in code and "UNIQUE (NIVO_ID, KORISNIK_ID)" in code
    assert code.rstrip().endswith("COMMIT;")


class _Result:
    def all(self):
        return []

    def one(self):
        return (0, None)

    def first(self):
        return None

    def scalars(self):
        return self

    def scalar(self):
        return 0


class _CompileDb:
    def __init__(self):
        self.sql: list[str] = []

    def execute(self, stmt):
        self.sql.append(str(stmt.compile(dialect=oracle.dialect())).upper())
        return _Result()


def test_game_repository_compiles_for_oracle():
    db = _CompileDb()
    repo = GameRepository(db)
    d = datetime.date(2026, 11, 26)
    repo.get_level(d)
    repo.get_result(1, 1)
    repo.get_result_for_update(1, 1)
    repo.primary_orgjed(1)
    repo.orgjed_average(1, "318")
    repo.solved_dates(1, d)
    repo.levels_in_month(datetime.date(2026, 12, 1), datetime.date(2027, 1, 1))
    repo.results_for_levels(1, [1, 2])
    repo.solved_count_in_month(1, datetime.date(2026, 12, 1))
    joined = "\n".join(db.sql)
    assert "PULS_IGRA_NIVOI" in joined and "PULS_IGRA_REZULTATI" in joined and "FOR UPDATE" in joined
    assert "HR." not in joined and "IIS." not in joined and "SELECT *" not in joined
