"""Bodovi za mesecne rang liste (cist Python, bez baze).

GOMEX PUTANJA, po nivou (prvo resenje):
- osnovni bodovi = 50 + 5 x redni broj nivoa u mesecu (nivo 1 = 55, nivo 31 = 205)
- brzina: do 50 bodova - pun bonus do 30 s, nula od 5 min, linearno izmedju
- niz: +10 za svaki dan u nizu (danasnji ukljucen), najvise +70
- nadoknada (nivo resen posle svog dana, do kraja meseca): pola od (osnovni + brzina), bez niza

PULS IZAZOV, po kvizu:
- 100 po tacnom odgovoru
- brzina: 1 bod po preostaloj sekundi, samo ako je bar jedan odgovor tacan
"""

import datetime

IGRA_OSNOVNI = 50
IGRA_PO_NIVOU = 5
IGRA_BRZINA_MAX = 50
IGRA_BRZINA_PUN_MS = 30_000
IGRA_BRZINA_NULA_MS = 300_000
IGRA_NIZ_PO_DANU = 10
IGRA_NIZ_MAX = 70

KVIZ_PO_TACNOM = 100


def month_start(d: datetime.date | datetime.datetime) -> datetime.date:
    return datetime.date(d.year, d.month, 1)


def next_month(m: datetime.date) -> datetime.date:
    return datetime.date(m.year + (m.month // 12), m.month % 12 + 1, 1)


def previous_month(m: datetime.date) -> datetime.date:
    return datetime.date(m.year - (1 if m.month == 1 else 0), 12 if m.month == 1 else m.month - 1, 1)


def days_in_month(m: datetime.date) -> int:
    return (next_month(m) - m).days


def game_speed_bonus(trajanje_ms: int) -> int:
    if trajanje_ms <= IGRA_BRZINA_PUN_MS:
        return IGRA_BRZINA_MAX
    if trajanje_ms >= IGRA_BRZINA_NULA_MS:
        return 0
    udeo = (IGRA_BRZINA_NULA_MS - trajanje_ms) / (IGRA_BRZINA_NULA_MS - IGRA_BRZINA_PUN_MS)
    return round(IGRA_BRZINA_MAX * udeo)


def game_points(redni_broj: int, trajanje_ms: int, niz_dana: int, nadoknada: bool) -> dict:
    """{'osnovni', 'bonus_brzina', 'bonus_niz', 'bodovi'} za prvo resenje nivoa."""
    osnovni = IGRA_OSNOVNI + IGRA_PO_NIVOU * int(redni_broj)
    brzina = game_speed_bonus(int(trajanje_ms))
    if nadoknada:
        osnovni, brzina, niz = osnovni // 2, brzina // 2, 0
    else:
        niz = min(IGRA_NIZ_MAX, IGRA_NIZ_PO_DANU * max(0, int(niz_dana)))
    return {"osnovni": osnovni, "bonus_brzina": brzina, "bonus_niz": niz, "bodovi": osnovni + brzina + niz}


def quiz_points(broj_tacnih: int, preostalo_sekundi: int) -> dict:
    """{'osnovni', 'bonus_brzina', 'bodovi'} za zavrsen pokusaj kviza."""
    osnovni = KVIZ_PO_TACNOM * max(0, int(broj_tacnih))
    brzina = max(0, int(preostalo_sekundi)) if broj_tacnih > 0 else 0
    return {"osnovni": osnovni, "bonus_brzina": brzina, "bodovi": osnovni + brzina}
