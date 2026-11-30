import datetime

from pydantic import BaseModel, Field

STATUS_ENUM = ["NIJE_POCETO", "U_TOKU", "RESENO"]


class GameDailyResponse(BaseModel):
    datum: datetime.date = Field(description="Današnji dan (lokalno vreme servera).")
    velicina: int = Field(description="Tabla je velicina x velicina polja.")
    broj_tacaka: int
    status: str = Field(json_schema_extra={"enum": STATUS_ENUM})
    moje_vreme_ms: int | None = Field(description="Vreme prvog rešenja; null dok nije rešeno.")
    niz_dana: int = Field(description="Koliko dana zaredom sam rešio nivo (danas ili do juče).")
    prosek_orgjed_ms: int | None = Field(description="Prosek moje prodavnice (od 3 rešenja), inače null.")
    broj_resenih_orgjed: int | None
    redni_broj: int = Field(default=0, description="Nivo u mesecu (= dan u mesecu, 1-31).")
    bodovi: int = Field(default=0, description="Bodovi za ovaj nivo (0 dok nije rešen).")
    nadoknada: bool = Field(default=False, description="true = rešen posle svog dana (pola bodova).")


class GameLevelResponse(BaseModel):
    datum: datetime.date
    velicina: int
    tacke: list[list[int]] = Field(description="Tačke redom kao [red, kolona]; prva je start, poslednja kasa.")
    zidovi: list[list[int]] = Field(description="Zid između dva susedna polja: [red1, kol1, red2, kol2].")
    status: str = Field(description="U_TOKU ili RESENO (ponovna igra se ne računa).")
    redni_broj: int = Field(default=0, description="Nivo u mesecu (= dan u mesecu).")
    nadoknada: bool = Field(default=False, description="true = propušten dan, rešenje donosi pola bodova.")


class GameResultRequest(BaseModel):
    datum: datetime.date = Field(description="`datum` nivoa iz /game/daily/start.")
    putanja: list[list[int]] = Field(
        min_length=1, max_length=100, description="Sva polja redom kao [red, kolona], od tačke 1 do kase."
    )


class GameResultResponse(GameDailyResponse):
    prvo_resenje: bool = Field(description="true = ovo rešenje je upisano; false = nivo je već bio rešen.")
    osnovni_bodovi: int | None = Field(default=None, description="50 + 5 x nivo (pola za nadoknadu); samo uz prvo rešenje.")
    bonus_brzina: int = Field(default=0, description="Do 50 bodova za brzinu (pola za nadoknadu).")
    bonus_niz: int = Field(default=0, description="+10 po danu u nizu, najviše 70 (ne za nadoknadu).")
    mesecni_bodovi: int | None = Field(default=None, description="Moj zbir za tekući mesec.")
    pozicija_prodavnica: int | None = None
    pozicija_kompanija: int | None = None


MAPA_STANJA = ["RESENO", "NADOKNADJENO", "PROPUSTENO", "DANAS", "ZAKLJUCANO"]


class GameMonthLevelOut(BaseModel):
    redni_broj: int = Field(description="Nivo = dan u mesecu.")
    datum: datetime.date
    stanje: str = Field(json_schema_extra={"enum": MAPA_STANJA})
    bodovi: int
    velicina: int
    broj_tacaka: int
    moje_vreme_ms: int | None
    max_bodova: int = Field(description="Osnovni bodovi + pun bonus za brzinu (bez niza).")


class GameMonthResponse(BaseModel):
    mesec: str = Field(examples=["2026-12"])
    danas: datetime.date
    broj_dana: int
    reseno: int
    moji_bodovi: int
    niz_dana: int
    pozicija_prodavnica: int | None
    pozicija_kompanija: int | None
    broj_igraca: int
    nivoi: list[GameMonthLevelOut]
