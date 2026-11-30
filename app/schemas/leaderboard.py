import datetime

from pydantic import BaseModel, Field

MODULI_ENUM = ["IGRA", "KVIZ"]
POGLEDI_ENUM = ["PRODAVNICA", "KOMPANIJA", "PRODAVNICE"]


class LeaderboardPrizeOut(BaseModel):
    pozicija: int = Field(description="1, 2 ili 3 (mesto u kompaniji).")
    opis: str = Field(description="Nagrada koju je HR uneo, npr. „Vaučer 5.000 din“.")


class LeaderboardMeOut(BaseModel):
    pozicija_kompanija: int | None = Field(description="Moje mesto u kompaniji; null dok nemam bodova.")
    pozicija_prodavnica: int | None
    bodovi: int
    broj_ucesca: int = Field(description="Broj rešenih nivoa (IGRA) ili odigranih kvizova (KVIZ).")
    broj_u_prodavnici: int = Field(description="Koliko igrača iz moje prodavnice ima bodove.")
    orgjed_naziv: str | None
    sakriven: bool = Field(description="Da li sam se sakrio sa rang liste (drugi me vide kao „Zaposleni“).")


class LeaderboardEntryOut(BaseModel):
    pozicija: int
    ime: str = Field(description="Ime i prezime, ili „Zaposleni“ ako se zaposleni sakrio.")
    orgjed_naziv: str | None
    bodovi: int
    broj_ucesca: int
    ja: bool
    sakriven: bool


class LeaderboardStoreOut(BaseModel):
    pozicija: int
    naziv: str
    broj_igraca: int
    prosek_bodova: int = Field(description="Prosek bodova po igraču.")
    moja: bool


class LeaderboardMyStoreOut(BaseModel):
    pozicija: int
    prosek_bodova: int
    broj_igraca: int
    ukupno_prodavnica: int


class LeaderboardResponse(BaseModel):
    modul: str = Field(json_schema_extra={"enum": MODULI_ENUM})
    mesec: str = Field(examples=["2026-12"])
    pogled: str = Field(json_schema_extra={"enum": POGLEDI_ENUM})
    zakljucano: bool = Field(description="true = mesec je završen i lista je konačna.")
    tekuci: bool
    preostalo_dana: int
    broj_igraca: int
    nagrade: list[LeaderboardPrizeOut] = Field(description="Prazno ako HR nije uneo nagradu (tada samo pehar).")
    moje: LeaderboardMeOut
    stavke: list[LeaderboardEntryOut] = Field(
        description="PRODAVNICA: svi iz moje prodavnice. KOMPANIJA: prvih 50. PRODAVNICE: prazno."
    )
    prodavnice: list[LeaderboardStoreOut] = Field(description="Samo za pogled PRODAVNICE: prvih 20.")
    moja_prodavnica: LeaderboardMyStoreOut | None


class LeaderboardSettingsRequest(BaseModel):
    sakriven: bool


class LeaderboardSettingsResponse(BaseModel):
    sakriven: bool


class AchievementOut(BaseModel):
    id: int
    sifra: str
    naziv: str
    opis: str
    modul: str = Field(json_schema_extra={"enum": MODULI_ENUM})
    mesec: str
    pozicija: int | None
    bodovi: int | None
    datum_dodele: datetime.datetime


class AchievementCatalogOut(BaseModel):
    sifra: str
    naziv: str
    opis: str
    broj: int = Field(description="Koliko puta sam ga osvojio ove godine.")


class AchievementsResponse(BaseModel):
    godina: int
    godine: list[int]
    ukupno: int
    katalog: list[AchievementCatalogOut]
    stavke: list[AchievementOut]


# ================================================================== admin
class AdminLeaderboardEntryOut(BaseModel):
    pozicija: int
    pozicija_prodavnica: int | None
    korisnik_id: int
    platni_broj: str | None
    ime: str
    orgjed_sifra: str | None
    orgjed_naziv: str | None
    bodovi: int
    broj_ucesca: int
    ukupno_vreme_ms: int
    sakriven: bool


class AdminLeaderboardResponse(BaseModel):
    modul: str
    mesec: str
    zakljucano: bool
    nagrade: list[LeaderboardPrizeOut]
    stavke: list[AdminLeaderboardEntryOut]


class AdminExcludedOut(BaseModel):
    korisnik_id: int
    platni_broj: str | None
    ime: str
    razlog: str | None
    izmenio_platni_broj: str | None
    datum_izmene: datetime.datetime | None


class AdminExclusionRequest(BaseModel):
    platni_broj: str = Field(min_length=1, max_length=30)
    iskljucen: bool
    razlog: str | None = Field(default=None, max_length=500)


class AdminExclusionResponse(BaseModel):
    korisnik_id: int
    platni_broj: str
    iskljucen: bool
    razlog: str | None


class AdminPrizeItem(BaseModel):
    pozicija: int = Field(ge=1, le=3)
    opis: str | None = Field(default=None, max_length=500, description="Prazno ili null briše nagradu.")


class AdminPrizesRequest(BaseModel):
    nagrade: list[AdminPrizeItem] = Field(min_length=1, max_length=3)


class AdminPrizeOut(BaseModel):
    pozicija: int
    opis: str | None


class AdminPrizesResponse(BaseModel):
    modul: str
    mesec: str
    nagrade: list[AdminPrizeOut]
