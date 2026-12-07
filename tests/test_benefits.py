"""MOJE POGODNOSTI: servis zaposlenog, admin (pogodnosti, kategorije, partneri), HTTP,
SQL 016 i Oracle upiti."""

import datetime
import itertools
import pathlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import oracle

from app.api.v1 import admin_benefits as admin_mod
from app.api.v1 import benefits as benefits_mod
from app.core.exceptions import (
    BenefitCategoryAlreadyExistsError,
    BenefitCategoryNotFoundError,
    BenefitNotAvailableError,
    BenefitNotFoundError,
    BenefitPartnerNotFoundError,
    ValidationBusinessError,
)
from app.core.modules import MODULE_CODES
from app.dependencies.auth import get_current_ready_user
from app.dependencies.portal_auth import require_portal_admin_or_hr
from app.main import app
from app.models.pogodnost import Pogodnost, PogodnostKategorija, PogodnostPartner
from app.repositories.benefit_repository import BenefitRepository
from app.services.benefit_admin_service import BenefitAdminService
from app.services.benefit_service import BenefitService
from tests.fakes import make_korisnik

NOW = datetime.datetime(2026, 12, 1, 16, 0, 0)
SQL_016 = pathlib.Path(__file__).resolve().parents[1] / "sql" / "016_pogodnosti_module.sql"
_ids = itertools.count(9000)
AUDIT = dict(kreirao_platni_broj="SISTEM", izmenio_platni_broj="SISTEM", datum_kreiranja=NOW, datum_izmene=NOW)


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
        return self.enabled and kod == "POGODNOSTI"


class FakeAudit:
    def __init__(self):
        self.entries = []

    def log(self, akcija, **kw):
        self.entries.append((akcija, kw))


class FakeRepo:
    def __init__(self):
        self.benefits = [
            Pogodnost(id=1, naziv="Administrativna zabrana", kratak_opis="Do 50% zarade.", opis="Pravila.",
                      kontakt_sluzba="Služba obračuna zarada", kontakt_telefon="066/858-48-33", redosled=10,
                      aktivna="D", **AUDIT),
            Pogodnost(id=2, naziv="Stara", kratak_opis=None, opis="x", kontakt_sluzba=None, kontakt_telefon=None,
                      redosled=20, aktivna="N", **AUDIT),
        ]
        self.cats = [
            PogodnostKategorija(id=10, naziv="Optika", redosled=20, aktivna="D", **AUDIT),
            PogodnostKategorija(id=11, naziv="Turizam", redosled=10, aktivna="D", **AUDIT),
            PogodnostKategorija(id=12, naziv="Ugašena", redosled=5, aktivna="N", **AUDIT),
            PogodnostKategorija(id=13, naziv="Prazna", redosled=30, aktivna="D", **AUDIT),
        ]
        self.partners = [
            self._p(100, 1, 10, "Den Optika", tel="023528297", tel2="0605580535", redosled=20),
            self._p(101, 1, 10, "Sani Optik", redosled=10),
            self._p(102, 1, 11, "Globo Tours"),
            self._p(103, 1, 12, "U ugašenoj kategoriji"),
            self._p(104, 1, 10, "Neaktivan", aktivan="N"),
            self._p(105, 2, 10, "Druga pogodnost"),
        ]

    @staticmethod
    def _p(pid, bid, kid, naziv, tel=None, tel2=None, redosled=0, aktivan="D"):
        return PogodnostPartner(id=pid, pogodnost_id=bid, kategorija_id=kid, naziv=naziv, adresa="Adresa 1",
                                mesto="Zrenjanin", telefon=tel, telefon_dodatni=tel2, napomena=None,
                                redosled=redosled, aktivan=aktivan, **AUDIT)

    def add(self, obj):
        obj.id = next(_ids)
        target = {Pogodnost: self.benefits, PogodnostKategorija: self.cats, PogodnostPartner: self.partners}
        target[type(obj)].append(obj)
        return obj

    def list_benefits(self, aktivna=None):
        return sorted((p for p in self.benefits if aktivna is None or p.aktivna == aktivna),
                      key=lambda p: (p.redosled, p.id))

    def get_benefit(self, bid):
        return next((p for p in self.benefits if int(p.id) == bid), None)

    get_benefit_for_update = get_benefit

    def active_partner_counts(self, ids):
        active = {int(k.id) for k in self.cats if k.aktivna == "D"}
        out = {}
        for x in self.partners:
            if int(x.pogodnost_id) in ids and x.aktivan == "D" and int(x.kategorija_id) in active:
                out[int(x.pogodnost_id)] = out.get(int(x.pogodnost_id), 0) + 1
        return out

    def list_categories(self, aktivna=None):
        return sorted((k for k in self.cats if aktivna is None or k.aktivna == aktivna),
                      key=lambda k: (k.redosled, k.naziv))

    def get_category(self, kid):
        return next((k for k in self.cats if int(k.id) == kid), None)

    get_category_for_update = get_category

    def category_by_name(self, naziv):
        return next((k for k in self.cats if k.naziv.upper() == naziv.upper()), None)

    def list_partners(self, bid, aktivan=None):
        return sorted((x for x in self.partners if int(x.pogodnost_id) == bid
                       and (aktivan is None or x.aktivan == aktivan)), key=lambda x: (x.redosled, x.naziv, x.id))

    def get_partner_for_update(self, pid):
        return next((x for x in self.partners if int(x.id) == pid), None)


def _setup(enabled=True):
    repo, audit, db = FakeRepo(), FakeAudit(), FakeDb()
    svc = BenefitService(FakeDb(), repository=repo, module_access=FakeModules(enabled))
    admin = BenefitAdminService(db, repository=repo, audit_service=audit, now_fn=lambda: NOW)
    ana = make_korisnik(id=1, platni_broj="111")
    hr = make_korisnik(id=9, platni_broj="999")
    return svc, admin, repo, audit, db, ana, hr


# ================================================================ zaposleni
def test_list_and_detail_show_only_active_data_grouped_by_category():
    svc, _, _, _, _, ana, _ = _setup()
    assert svc.list(ana) == [{"id": 1, "naziv": "Administrativna zabrana", "kratak_opis": "Do 50% zarade.",
                              "broj_partnera": 3}]
    d = svc.detail(ana, 1)
    assert d["kontakt"] == {"sluzba": "Služba obračuna zarada", "telefon": "066/858-48-33"}
    # Redosled kategorija iz sifarnika; neaktivna i prazna kategorija i neaktivan partner se ne vide.
    assert [k["naziv"] for k in d["kategorije"]] == ["Turizam", "Optika"]
    assert [p["naziv"] for p in d["kategorije"][1]["partneri"]] == ["Sani Optik", "Den Optika"]
    assert d["kategorije"][1]["partneri"][1]["telefon_dodatni"] == "0605580535"
    with pytest.raises(BenefitNotFoundError):
        svc.detail(ana, 2)  # neaktivna pogodnost
    with pytest.raises(BenefitNotFoundError):
        svc.detail(ana, 404)


def test_module_must_be_enabled():
    svc, *_rest = _setup(enabled=False)
    ana = make_korisnik(id=1)
    with pytest.raises(BenefitNotAvailableError):
        svc.list(ana)
    with pytest.raises(BenefitNotAvailableError):
        svc.detail(ana, 1)


def test_contact_is_hidden_when_empty():
    svc, admin, repo, _, _, ana, hr = _setup()
    admin.update_benefit(hr, 1, {"naziv": "Administrativna zabrana", "opis": "Pravila.", "aktivna": True})
    assert svc.detail(ana, 1)["kontakt"] is None


def test_pogodnosti_tile_is_last():
    assert MODULE_CODES[-1] == "POGODNOSTI"


# ==================================================================== admin
def test_admin_benefit_create_update_and_audit():
    _, admin, repo, audit, db, _, hr = _setup()
    created = admin.create_benefit(hr, {"naziv": "  Nova  ", "opis": "Opis\r\n\r\n\r\nviše redova",
                                        "kontakt_sluzba": "Služba", "kontakt_telefon": " 066 / 123 ",
                                        "redosled": 5, "aktivna": False})
    assert created["naziv"] == "Nova" and created["opis"] == "Opis\n\nviše redova"
    assert created["kontakt_telefon"] == "066 / 123" and created["aktivna"] is False
    assert created["kreirao_platni_broj"] == "999" and audit.entries[-1][0] == "ADMIN_BENEFIT_CREATED"
    data = {"naziv": "Nova", "opis": "Opis\n\nviše redova", "kontakt_sluzba": "Služba",
            "kontakt_telefon": "066 / 123", "redosled": 5, "aktivna": False}
    before = len(audit.entries)
    admin.update_benefit(hr, created["id"], data)
    assert len(audit.entries) == before  # identicna izmena je no-op
    upd = admin.update_benefit(hr, created["id"], {**data, "aktivna": True})
    assert upd["aktivna"] is True and audit.entries[-1][0] == "ADMIN_BENEFIT_UPDATED"
    assert [b["id"] for b in admin.list_benefits()][:2] == [created["id"], 1]
    detail = admin.get_benefit(1)
    assert detail["broj_partnera"] == 3 and len(detail["partneri"]) == 5  # i neaktivni
    with pytest.raises(ValidationBusinessError):
        admin.create_benefit(hr, {"naziv": "X", "opis": "Y", "kontakt_telefon": "zovi me"})
    with pytest.raises(ValidationBusinessError):
        admin.create_benefit(hr, {"naziv": " ", "opis": "Y"})
    with pytest.raises(BenefitNotFoundError):
        admin.update_benefit(hr, 404, data)
    with pytest.raises(BenefitNotFoundError):
        admin.get_benefit(404)
    assert db.rolled_back >= 1


def test_admin_categories():
    _, admin, _, audit, _, _, hr = _setup()
    k = admin.create_category(hr, "Ogrev", 70, True)
    assert k["naziv"] == "Ogrev" and audit.entries[-1][0] == "ADMIN_BENEFIT_CATEGORY_CREATED"
    with pytest.raises(BenefitCategoryAlreadyExistsError):
        admin.create_category(hr, "ogrev", 1, True)
    with pytest.raises(BenefitCategoryAlreadyExistsError):
        admin.update_category(hr, k["id"], "Optika", 70, True)
    upd = admin.update_category(hr, k["id"], "Ogrev i drva", 75, False)
    assert upd["naziv"] == "Ogrev i drva" and upd["aktivna"] is False
    with pytest.raises(BenefitCategoryNotFoundError):
        admin.update_category(hr, 404, "X", 0, True)
    assert len(admin.list_categories()) == 5 and len(admin.list_categories(False)) == 2


def test_admin_partners():
    _, admin, _, audit, _, _, hr = _setup()
    x = admin.create_partner(hr, 1, {"kategorija_id": 11, "naziv": "Moto Dane", "adresa": "Nikole Pašića 48",
                                     "mesto": "Zrenjanin", "telefon": "023525523", "napomena": ""})
    assert x["kategorija_naziv"] == "Turizam" and x["napomena"] is None and x["aktivan"] is True
    assert audit.entries[-1][0] == "ADMIN_BENEFIT_PARTNER_CREATED"
    upd = admin.update_partner(hr, 1, x["id"], {"kategorija_id": 10, "naziv": "Moto Dane", "aktivan": False})
    assert upd["kategorija_naziv"] == "Optika" and upd["aktivan"] is False and upd["adresa"] is None
    assert len(admin.list_partners(1)) == 6 and len(admin.list_partners(1, True)) == 4
    with pytest.raises(BenefitCategoryNotFoundError):
        admin.create_partner(hr, 1, {"kategorija_id": 404, "naziv": "X"})
    with pytest.raises(BenefitNotFoundError):
        admin.create_partner(hr, 404, {"kategorija_id": 10, "naziv": "X"})
    with pytest.raises(BenefitPartnerNotFoundError):
        admin.update_partner(hr, 2, x["id"], {"kategorija_id": 10, "naziv": "X"})  # partner druge pogodnosti
    with pytest.raises(BenefitNotFoundError):
        admin.list_partners(404)


# ================================================================ HTTP
@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_http_flow(client):
    svc, admin, _, _, _, ana, hr = _setup()
    app.dependency_overrides[benefits_mod.get_benefit_service] = lambda: svc
    app.dependency_overrides[admin_mod.get_benefit_admin_service] = lambda: admin
    app.dependency_overrides[get_current_ready_user] = lambda: ana
    app.dependency_overrides[require_portal_admin_or_hr] = lambda: hr
    items = client.get("/api/v1/benefits").json()["items"]
    assert items[0]["naziv"] == "Administrativna zabrana" and items[0]["broj_partnera"] == 3
    d = client.get("/api/v1/benefits/1").json()
    assert d["kontakt"]["telefon"] == "066/858-48-33" and d["kategorije"][0]["naziv"] == "Turizam"
    assert client.get("/api/v1/benefits/2").json()["error"]["code"] == "BENEFIT_NOT_FOUND"
    assert len(client.get("/api/v1/admin/benefits").json()["items"]) == 2
    assert len(client.get("/api/v1/admin/benefits/1").json()["partneri"]) == 5
    new = client.post("/api/v1/admin/benefits", json={"naziv": "Popusti", "opis": "Opis."})
    assert new.status_code == 201 and new.json()["aktivna"] is True
    assert client.put(f"/api/v1/admin/benefits/{new.json()['id']}",
                      json={"naziv": "Popusti", "opis": "Opis.", "aktivna": False}).json()["aktivna"] is False
    cat = client.post("/api/v1/admin/benefit-categories", json={"naziv": "Ogrev", "redosled": 60})
    assert cat.status_code == 201
    dup = client.post("/api/v1/admin/benefit-categories", json={"naziv": "Ogrev"})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "BENEFIT_CATEGORY_ALREADY_EXISTS"
    assert client.put(f"/api/v1/admin/benefit-categories/{cat.json()['id']}",
                      json={"naziv": "Ogrev", "aktivna": False}).json()["aktivna"] is False
    assert len(client.get("/api/v1/admin/benefit-categories").json()["items"]) == 5
    par = client.post("/api/v1/admin/benefits/1/partners", json={"kategorija_id": 10, "naziv": "Optika Zenit"})
    assert par.status_code == 201
    pid = par.json()["id"]
    assert client.put(f"/api/v1/admin/benefits/1/partners/{pid}",
                      json={"kategorija_id": 10, "naziv": "Optika Zenit KB", "aktivan": False}
                      ).json()["naziv"] == "Optika Zenit KB"
    assert len(client.get("/api/v1/admin/benefits/1/partners", params={"aktivan": True}).json()["items"]) == 4
    bad = client.post("/api/v1/admin/benefits/1/partners", json={"kategorija_id": 10, "naziv": "X",
                                                                 "telefon": "abc"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "VALIDATION_ERROR"


def test_http_requires_bearer_and_module(client):
    assert client.get("/api/v1/benefits").status_code == 401
    off, *_ = _setup(enabled=False)
    app.dependency_overrides[benefits_mod.get_benefit_service] = lambda: off
    app.dependency_overrides[get_current_ready_user] = lambda: make_korisnik(id=1)
    resp = client.get("/api/v1/benefits")
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "BENEFIT_NOT_AVAILABLE"
    paths = app.openapi()["paths"]
    for p in ("/api/v1/benefits", "/api/v1/benefits/{pogodnost_id}", "/api/v1/admin/benefits",
              "/api/v1/admin/benefits/{pogodnost_id}", "/api/v1/admin/benefits/{pogodnost_id}/partners",
              "/api/v1/admin/benefits/{pogodnost_id}/partners/{partner_id}", "/api/v1/admin/benefit-categories",
              "/api/v1/admin/benefit-categories/{kategorija_id}"):
        assert p in paths


# ================================================================ SQL i Oracle
def test_sql_016_is_additive_and_seeds_partners():
    sql = SQL_016.read_text(encoding="utf-8")
    code = "\n".join(line.split("--", 1)[0] for line in sql.splitlines())
    upper = code.upper()
    for forbidden in ("DROP ", "DELETE FROM", "TRUNCATE", "ALTER TABLE", "HR.", "IIS.", "UPDATE "):
        assert forbidden not in upper
    for table in ("PULS_POGODNOSTI", "PULS_POGODNOST_KATEGORIJE", "PULS_POGODNOST_PARTNERI"):
        assert f"CREATE TABLE {table} (" in upper
    assert "MERGE INTO PULS_POGODNOSTI" in upper and "MERGE INTO PULS_POGODNOST_KATEGORIJE" in upper
    assert "WHERE NOT EXISTS" in upper and upper.rstrip().endswith("COMMIT;")
    # Pomoc: samo sluzba i broj, bez imena zaposlenih.
    assert "'Služba obračuna zarada', '066/858-48-33'" in code
    assert "Slađ" not in sql and "Ac" + "i iz" not in sql
    assert code.count("AS TELEFON_DODATNI") == 31  # lokacije partnera iz tabele
    assert code.count("AS NAZIV, ") - code.count("AS KATEGORIJA, ") == 11  # kategorije
    # Latin-2 baza: bez znakova koje EE8ISO8859P2 ne cuva.
    sql.encode("iso8859_2")


class _Result:
    def all(self):
        return []

    def first(self):
        return None

    def scalars(self):
        return self


class _CompileDb:
    def __init__(self):
        self.sql: list[str] = []

    def execute(self, stmt):
        self.sql.append(str(stmt.compile(dialect=oracle.dialect())).upper())
        return _Result()


def test_repository_compiles_for_oracle():
    db = _CompileDb()
    repo = BenefitRepository(db)
    repo.list_benefits("D")
    repo.list_benefits()
    repo.get_benefit(1)
    repo.get_benefit_for_update(1)
    repo.active_partner_counts([1, 2])
    repo.list_categories("D")
    repo.get_category(1)
    repo.get_category_for_update(1)
    repo.category_by_name("Optika")
    repo.list_partners(1, "D")
    repo.get_partner_for_update(1)
    joined = "\n".join(db.sql)
    for t in ("PULS_POGODNOSTI", "PULS_POGODNOST_KATEGORIJE", "PULS_POGODNOST_PARTNERI", "FOR UPDATE", "GROUP BY"):
        assert t in joined
    assert "HR.KADROVI" not in joined and "IIS." not in joined and "HR.UGOVOR" not in joined
