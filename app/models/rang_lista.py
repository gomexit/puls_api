"""Mesecne RANG LISTE, nagrade i DOSTIGNUCA (Puls izazov + Gomex putanja) - sql/015_rang_liste_module.sql."""

import datetime

from sqlalchemy import CHAR, DATE, TIMESTAMP, VARCHAR, Numeric
from sqlalchemy.dialects.oracle import NVARCHAR2
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base

MODUL_KVIZ = "KVIZ"
MODUL_IGRA = "IGRA"
MODULI = (MODUL_KVIZ, MODUL_IGRA)

# Pogledi rang liste u aplikaciji.
POGLED_PRODAVNICA = "PRODAVNICA"  # svi iz moje org. jedinice
POGLED_KOMPANIJA = "KOMPANIJA"  # prvih N u kompaniji + moje mesto
POGLED_PRODAVNICE = "PRODAVNICE"  # prosek bodova po igracu, po org. jedinici
POGLEDI = (POGLED_PRODAVNICA, POGLED_KOMPANIJA, POGLED_PRODAVNICE)

# Dostignuca (bedzevi). Redosled je redosled prikaza u aplikaciji.
DOSTIGNUCE_PEHAR_ZLATNI = "PEHAR_ZLATNI"
DOSTIGNUCE_PEHAR_SREBRNI = "PEHAR_SREBRNI"
DOSTIGNUCE_PEHAR_BRONZANI = "PEHAR_BRONZANI"
DOSTIGNUCE_PRVI_U_PRODAVNICI = "PRVI_U_PRODAVNICI"
DOSTIGNUCE_NIZ_7 = "NIZ_7"
DOSTIGNUCE_NIZ_30 = "NIZ_30"
DOSTIGNUCE_SVI_NIVOI_MESECA = "SVI_NIVOI_MESECA"
DOSTIGNUCE_SVE_TACNO = "SVE_TACNO"
PEHARI_PO_MESTU = {1: DOSTIGNUCE_PEHAR_ZLATNI, 2: DOSTIGNUCE_PEHAR_SREBRNI, 3: DOSTIGNUCE_PEHAR_BRONZANI}

# sifra -> (naziv, opis) za aplikaciju i push.
DOSTIGNUCA = {
    DOSTIGNUCE_PEHAR_ZLATNI: ("Zlatni pehar", "1. mesto u kompaniji za mesec"),
    DOSTIGNUCE_PEHAR_SREBRNI: ("Srebrni pehar", "2. mesto u kompaniji za mesec"),
    DOSTIGNUCE_PEHAR_BRONZANI: ("Bronzani pehar", "3. mesto u kompaniji za mesec"),
    DOSTIGNUCE_PRVI_U_PRODAVNICI: ("Prvi u prodavnici", "1. mesto u svojoj org. jedinici za mesec"),
    DOSTIGNUCE_NIZ_7: ("Nedelja bez pauze", "7 dana zaredom rešen nivo na vreme"),
    DOSTIGNUCE_NIZ_30: ("Mesec bez pauze", "30 dana zaredom rešen nivo na vreme"),
    DOSTIGNUCE_SVI_NIVOI_MESECA: ("Ceo mesec", "Rešeni svi nivoi u mesecu"),
    DOSTIGNUCE_SVE_TACNO: ("Sve tačno", "Svi odgovori tačni u kvizu"),
}


class RangLista(Base):
    """Konacna (zakljucana) mesecna lista. Tekuci mesec se racuna uzivo."""

    __tablename__ = "PULS_RANG_LISTE"

    id: Mapped[int] = mapped_column("ID", Numeric(19, 0), primary_key=True)
    modul: Mapped[str] = mapped_column("MODUL", VARCHAR(20))
    mesec: Mapped[datetime.date] = mapped_column("MESEC", DATE)
    korisnik_id: Mapped[int] = mapped_column("KORISNIK_ID", Numeric(19, 0))
    orgjed_sifra: Mapped[str | None] = mapped_column("ORGJED_SIFRA", VARCHAR(50), nullable=True)
    bodovi: Mapped[int] = mapped_column("BODOVI", Numeric(8, 0))
    broj_ucesca: Mapped[int] = mapped_column("BROJ_UCESCA", Numeric(4, 0))
    ukupno_vreme_ms: Mapped[int] = mapped_column("UKUPNO_VREME_MS", Numeric(12, 0))
    pozicija_kompanija: Mapped[int] = mapped_column("POZICIJA_KOMPANIJA", Numeric(6, 0))
    pozicija_orgjed: Mapped[int | None] = mapped_column("POZICIJA_ORGJED", Numeric(6, 0), nullable=True)
    datum_zakljucavanja: Mapped[datetime.datetime] = mapped_column("DATUM_ZAKLJUCAVANJA", TIMESTAMP(timezone=False))


class RangListaKorisnik(Base):
    __tablename__ = "PULS_RANG_LISTA_KORISNICI"

    korisnik_id: Mapped[int] = mapped_column("KORISNIK_ID", Numeric(19, 0), primary_key=True)
    sakriven: Mapped[str] = mapped_column("SAKRIVEN", CHAR(1), default="N")
    iskljucen: Mapped[str] = mapped_column("ISKLJUCEN", CHAR(1), default="N")
    razlog: Mapped[str | None] = mapped_column("RAZLOG", NVARCHAR2(500), nullable=True)
    izmenio_platni_broj: Mapped[str | None] = mapped_column("IZMENIO_PLATNI_BROJ", VARCHAR(30), nullable=True)
    datum_izmene: Mapped[datetime.datetime] = mapped_column("DATUM_IZMENE", TIMESTAMP(timezone=False))


class RangNagrada(Base):
    __tablename__ = "PULS_RANG_NAGRADE"

    id: Mapped[int] = mapped_column("ID", Numeric(19, 0), primary_key=True)
    modul: Mapped[str] = mapped_column("MODUL", VARCHAR(20))
    mesec: Mapped[datetime.date] = mapped_column("MESEC", DATE)
    pozicija: Mapped[int] = mapped_column("POZICIJA", Numeric(1, 0))
    opis: Mapped[str] = mapped_column("OPIS", NVARCHAR2(500))
    kreirao_platni_broj: Mapped[str] = mapped_column("KREIRAO_PLATNI_BROJ", VARCHAR(30))
    izmenio_platni_broj: Mapped[str] = mapped_column("IZMENIO_PLATNI_BROJ", VARCHAR(30))
    datum_kreiranja: Mapped[datetime.datetime] = mapped_column("DATUM_KREIRANJA", TIMESTAMP(timezone=False))
    datum_izmene: Mapped[datetime.datetime] = mapped_column("DATUM_IZMENE", TIMESTAMP(timezone=False))


class Dostignuce(Base):
    __tablename__ = "PULS_DOSTIGNUCA"

    id: Mapped[int] = mapped_column("ID", Numeric(19, 0), primary_key=True)
    korisnik_id: Mapped[int] = mapped_column("KORISNIK_ID", Numeric(19, 0))
    sifra: Mapped[str] = mapped_column("SIFRA", VARCHAR(40))
    modul: Mapped[str] = mapped_column("MODUL", VARCHAR(20))
    mesec: Mapped[datetime.date] = mapped_column("MESEC", DATE)
    godina: Mapped[int] = mapped_column("GODINA", Numeric(4, 0))
    pozicija: Mapped[int | None] = mapped_column("POZICIJA", Numeric(6, 0), nullable=True)
    bodovi: Mapped[int | None] = mapped_column("BODOVI", Numeric(8, 0), nullable=True)
    orgjed_sifra: Mapped[str | None] = mapped_column("ORGJED_SIFRA", VARCHAR(50), nullable=True)
    datum_dodele: Mapped[datetime.datetime] = mapped_column("DATUM_DODELE", TIMESTAMP(timezone=False))
