import datetime

from pydantic import BaseModel, Field


# ================================================================ zaposleni
class BenefitSummaryOut(BaseModel):
    id: int
    naziv: str = Field(examples=["Administrativna zabrana"])
    kratak_opis: str | None = Field(default=None, examples=["Kupovina na rate kod partnera, do 50% zarade."])
    broj_partnera: int = Field(ge=0, description="Broj aktivnih partnera (lokacija).")


class BenefitListResponse(BaseModel):
    items: list[BenefitSummaryOut]


class BenefitContactOut(BaseModel):
    sluzba: str | None = Field(default=None, examples=["Služba obračuna zarada"])
    telefon: str | None = Field(default=None, examples=["066/858-48-33"])


class BenefitPartnerOut(BaseModel):
    id: int
    naziv: str
    adresa: str | None = None
    mesto: str | None = None
    telefon: str | None = None
    telefon_dodatni: str | None = None
    napomena: str | None = Field(default=None, examples=["U svim radnjama"])


class BenefitCategoryGroupOut(BaseModel):
    id: int
    naziv: str
    partneri: list[BenefitPartnerOut]


class BenefitDetailOut(BaseModel):
    id: int
    naziv: str
    kratak_opis: str | None = None
    opis: str = Field(description="Pravila pogodnosti; novi red je \\n.")
    kontakt: BenefitContactOut | None = Field(default=None, description="Kome se zaposleni obraća za pomoć.")
    kategorije: list[BenefitCategoryGroupOut] = Field(
        description="Aktivne kategorije u redosledu šifarnika, svaka sa aktivnim partnerima. Prazne se ne vraćaju."
    )


# ==================================================================== admin
class AdminAuditFields(BaseModel):
    kreirao_platni_broj: str
    izmenio_platni_broj: str
    datum_kreiranja: datetime.datetime
    datum_izmene: datetime.datetime


class AdminBenefitPartnerOut(AdminAuditFields, BenefitPartnerOut):
    pogodnost_id: int
    kategorija_id: int
    kategorija_naziv: str
    redosled: int
    aktivan: bool


class AdminBenefitOut(AdminAuditFields):
    id: int
    naziv: str
    kratak_opis: str | None = None
    opis: str
    kontakt_sluzba: str | None = None
    kontakt_telefon: str | None = None
    redosled: int
    aktivna: bool
    broj_partnera: int = Field(ge=0, description="Aktivni partneri u aktivnim kategorijama.")


class AdminBenefitDetailOut(AdminBenefitOut):
    partneri: list[AdminBenefitPartnerOut] = Field(description="Svi partneri, i neaktivni.")


class AdminBenefitListResponse(BaseModel):
    items: list[AdminBenefitOut]


class AdminBenefitRequest(BaseModel):
    naziv: str = Field(min_length=1, max_length=100)
    kratak_opis: str | None = Field(default=None, max_length=300)
    opis: str = Field(min_length=1, max_length=2000)
    kontakt_sluzba: str | None = Field(default=None, max_length=100, examples=["Služba obračuna zarada"])
    kontakt_telefon: str | None = Field(default=None, max_length=30, examples=["066/858-48-33"])
    redosled: int = Field(default=0, ge=0, le=99999)
    aktivna: bool = True


class AdminBenefitCategoryOut(AdminAuditFields):
    id: int
    naziv: str
    redosled: int
    aktivna: bool


class AdminBenefitCategoryListResponse(BaseModel):
    items: list[AdminBenefitCategoryOut]


class AdminBenefitCategoryRequest(BaseModel):
    naziv: str = Field(min_length=1, max_length=100)
    redosled: int = Field(default=0, ge=0, le=99999)
    aktivna: bool = True


class AdminBenefitPartnerListResponse(BaseModel):
    items: list[AdminBenefitPartnerOut]


class AdminBenefitPartnerRequest(BaseModel):
    kategorija_id: int
    naziv: str = Field(min_length=1, max_length=200)
    adresa: str | None = Field(default=None, max_length=200)
    mesto: str | None = Field(default=None, max_length=100)
    telefon: str | None = Field(default=None, max_length=30)
    telefon_dodatni: str | None = Field(default=None, max_length=30)
    napomena: str | None = Field(default=None, max_length=300, examples=["U svim radnjama"])
    redosled: int = Field(default=0, ge=0, le=99999)
    aktivan: bool = True
