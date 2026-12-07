"""Modul MOJE POGODNOSTI - sql/016_pogodnosti_module.sql."""

import datetime

from sqlalchemy import CHAR, TIMESTAMP, VARCHAR, Numeric
from sqlalchemy.dialects.oracle import NVARCHAR2
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class Pogodnost(Base):
    __tablename__ = "PULS_POGODNOSTI"

    id: Mapped[int] = mapped_column("ID", Numeric(19, 0), primary_key=True)
    naziv: Mapped[str] = mapped_column("NAZIV", NVARCHAR2(100))
    kratak_opis: Mapped[str | None] = mapped_column("KRATAK_OPIS", NVARCHAR2(300), nullable=True)
    opis: Mapped[str] = mapped_column("OPIS", NVARCHAR2(2000))
    kontakt_sluzba: Mapped[str | None] = mapped_column("KONTAKT_SLUZBA", NVARCHAR2(100), nullable=True)
    kontakt_telefon: Mapped[str | None] = mapped_column("KONTAKT_TELEFON", VARCHAR(30), nullable=True)
    redosled: Mapped[int] = mapped_column("REDOSLED", Numeric(5, 0), default=0)
    aktivna: Mapped[str] = mapped_column("AKTIVNA", CHAR(1), default="D")
    kreirao_platni_broj: Mapped[str] = mapped_column("KREIRAO_PLATNI_BROJ", VARCHAR(30))
    izmenio_platni_broj: Mapped[str] = mapped_column("IZMENIO_PLATNI_BROJ", VARCHAR(30))
    datum_kreiranja: Mapped[datetime.datetime] = mapped_column("DATUM_KREIRANJA", TIMESTAMP(timezone=False))
    datum_izmene: Mapped[datetime.datetime] = mapped_column("DATUM_IZMENE", TIMESTAMP(timezone=False))


class PogodnostKategorija(Base):
    __tablename__ = "PULS_POGODNOST_KATEGORIJE"

    id: Mapped[int] = mapped_column("ID", Numeric(19, 0), primary_key=True)
    naziv: Mapped[str] = mapped_column("NAZIV", NVARCHAR2(100))
    redosled: Mapped[int] = mapped_column("REDOSLED", Numeric(5, 0), default=0)
    aktivna: Mapped[str] = mapped_column("AKTIVNA", CHAR(1), default="D")
    kreirao_platni_broj: Mapped[str] = mapped_column("KREIRAO_PLATNI_BROJ", VARCHAR(30))
    izmenio_platni_broj: Mapped[str] = mapped_column("IZMENIO_PLATNI_BROJ", VARCHAR(30))
    datum_kreiranja: Mapped[datetime.datetime] = mapped_column("DATUM_KREIRANJA", TIMESTAMP(timezone=False))
    datum_izmene: Mapped[datetime.datetime] = mapped_column("DATUM_IZMENE", TIMESTAMP(timezone=False))


class PogodnostPartner(Base):
    __tablename__ = "PULS_POGODNOST_PARTNERI"

    id: Mapped[int] = mapped_column("ID", Numeric(19, 0), primary_key=True)
    pogodnost_id: Mapped[int] = mapped_column("POGODNOST_ID", Numeric(19, 0))
    kategorija_id: Mapped[int] = mapped_column("KATEGORIJA_ID", Numeric(19, 0))
    naziv: Mapped[str] = mapped_column("NAZIV", NVARCHAR2(200))
    adresa: Mapped[str | None] = mapped_column("ADRESA", NVARCHAR2(200), nullable=True)
    mesto: Mapped[str | None] = mapped_column("MESTO", NVARCHAR2(100), nullable=True)
    telefon: Mapped[str | None] = mapped_column("TELEFON", VARCHAR(30), nullable=True)
    telefon_dodatni: Mapped[str | None] = mapped_column("TELEFON_DODATNI", VARCHAR(30), nullable=True)
    napomena: Mapped[str | None] = mapped_column("NAPOMENA", NVARCHAR2(300), nullable=True)
    redosled: Mapped[int] = mapped_column("REDOSLED", Numeric(5, 0), default=0)
    aktivan: Mapped[str] = mapped_column("AKTIVAN", CHAR(1), default="D")
    kreirao_platni_broj: Mapped[str] = mapped_column("KREIRAO_PLATNI_BROJ", VARCHAR(30))
    izmenio_platni_broj: Mapped[str] = mapped_column("IZMENIO_PLATNI_BROJ", VARCHAR(30))
    datum_kreiranja: Mapped[datetime.datetime] = mapped_column("DATUM_KREIRANJA", TIMESTAMP(timezone=False))
    datum_izmene: Mapped[datetime.datetime] = mapped_column("DATUM_IZMENE", TIMESTAMP(timezone=False))
