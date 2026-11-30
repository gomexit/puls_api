from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_ready_user
from app.dependencies.portal_auth import require_portal_admin_or_hr
from app.models.korisnik import Korisnik
from app.schemas.common import ErrorResponse
from app.schemas.leaderboard import (
    MODULI_ENUM,
    POGLEDI_ENUM,
    AchievementsResponse,
    AdminExcludedOut,
    AdminExclusionRequest,
    AdminExclusionResponse,
    AdminLeaderboardResponse,
    AdminPrizesRequest,
    AdminPrizesResponse,
    LeaderboardResponse,
    LeaderboardSettingsRequest,
    LeaderboardSettingsResponse,
)
from app.services.leaderboard_service import LeaderboardService

router = APIRouter(prefix="/leaderboards", tags=["Rang liste"])
achievements_router = APIRouter(prefix="/achievements", tags=["Rang liste"])
admin_router = APIRouter(prefix="/admin/leaderboards", tags=["Admin rang liste"])

R_404 = {404: {"model": ErrorResponse, "description": "`LEADERBOARD_NOT_AVAILABLE` - modul nije uključen za mene."}}
R_422 = {422: {"model": ErrorResponse, "description": "`LEADERBOARD_INVALID_MONTH` (mesec GGGG-MM, ne u budućnosti)."}}
MODUL_PATH = Path(json_schema_extra={"enum": MODULI_ENUM}, description="IGRA (Gomex putanja) ili KVIZ (Puls izazov).")


def get_leaderboard_service(db: Session = Depends(get_db)) -> LeaderboardService:
    return LeaderboardService(db)


# ============================================================== aplikacija
@router.get(
    "/settings",
    response_model=LeaderboardSettingsResponse,
    summary="Moje podešavanje rang liste",
)
def get_settings(
    korisnik: Korisnik = Depends(get_current_ready_user),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> LeaderboardSettingsResponse:
    return LeaderboardSettingsResponse(**service.get_settings(korisnik))


@router.put(
    "/settings",
    response_model=LeaderboardSettingsResponse,
    summary="Sakrij me sa rang liste (ili vrati)",
    description="`sakriven=true`: i dalje se takmičim i vidim svoje mesto, a drugi me vide kao „Zaposleni“.",
)
def put_settings(
    body: LeaderboardSettingsRequest,
    korisnik: Korisnik = Depends(get_current_ready_user),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> LeaderboardSettingsResponse:
    return LeaderboardSettingsResponse(**service.set_hidden(korisnik, body.sakriven))


@router.get(
    "/{modul}",
    response_model=LeaderboardResponse,
    summary="Mesečna rang lista",
    description="Pogledi: PRODAVNICA (svi iz moje prodavnice), KOMPANIJA (prvih 50 i moje mesto), "
    "PRODAVNICE (prosek bodova po igraču, prodavnice sa bar 3 igrača). Bez `mesec` = tekući mesec. "
    "Redosled: više bodova, pa manje ukupno vreme.",
    responses={**R_404, **R_422},
)
def leaderboard(
    modul: str = MODUL_PATH,
    mesec: str | None = Query(default=None, description="GGGG-MM; podrazumevano tekući mesec."),
    pogled: str = Query(default="PRODAVNICA", json_schema_extra={"enum": POGLEDI_ENUM}),
    korisnik: Korisnik = Depends(get_current_ready_user),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> LeaderboardResponse:
    return LeaderboardResponse(**service.leaderboard(korisnik, modul.upper(), mesec, pogled.upper()))


@achievements_router.get(
    "",
    response_model=AchievementsResponse,
    summary="Moja dostignuća (pehari i bedževi) za godinu",
    description="Pehari za 1-3. mesto u kompaniji, „Prvi u prodavnici“ i bedževi (niz dana, ceo mesec, sve tačno). "
    "Skupljaju se cele godine.",
)
def achievements(
    godina: int | None = Query(default=None, ge=2026, le=2100),
    korisnik: Korisnik = Depends(get_current_ready_user),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> AchievementsResponse:
    return AchievementsResponse(**service.achievements(korisnik, godina))


# ================================================================= portal
@admin_router.get(
    "/excluded",
    response_model=list[AdminExcludedOut],
    summary="Zaposleni koje je HR isključio sa rang lista",
)
def excluded(
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> list[AdminExcludedOut]:
    return [AdminExcludedOut(**i) for i in service.admin_excluded()]


@admin_router.put(
    "/excluded",
    response_model=AdminExclusionResponse,
    summary="Isključi zaposlenog sa rang lista (ili vrati)",
    description="Isključen zaposleni ne vidi se ni na jednoj rang listi i ne dobija pehar. Upisuje se u audit.",
    responses={404: {"model": ErrorResponse, "description": "`LEADERBOARD_USER_NOT_FOUND`."}},
)
def set_excluded(
    body: AdminExclusionRequest,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> AdminExclusionResponse:
    return AdminExclusionResponse(**service.admin_set_excluded(actor, body.platni_broj, body.iskljucen, body.razlog))


@admin_router.get(
    "/{modul}",
    response_model=AdminLeaderboardResponse,
    summary="Puna rang lista za mesec (sa platnim brojevima)",
    description="Za dodelu nagrada. Uključuje i zaposlene koji su se sakrili u aplikaciji.",
    responses={**R_404, **R_422},
)
def admin_leaderboard(
    modul: str = MODUL_PATH,
    mesec: str | None = Query(default=None, description="GGGG-MM; podrazumevano tekući mesec."),
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> AdminLeaderboardResponse:
    return AdminLeaderboardResponse(**service.admin_leaderboard(modul.upper(), mesec))


@admin_router.get(
    "/{modul}/prizes",
    response_model=AdminPrizesResponse,
    summary="Nagrade za 1-3. mesto u mesecu",
    responses={**R_404, **R_422},
)
def admin_prizes(
    modul: str = MODUL_PATH,
    mesec: str | None = Query(default=None, description="GGGG-MM; može i budući mesec."),
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> AdminPrizesResponse:
    return AdminPrizesResponse(**service.admin_prizes(modul.upper(), mesec))


@admin_router.put(
    "/{modul}/prizes",
    response_model=AdminPrizesResponse,
    summary="Unos ili izmena nagrada za 1-3. mesto",
    description="Opciono. Bez nagrade pobednici dobijaju samo virtuelni pehar. Tekst nagrade ide u push pobedniku. "
    "Prazan `opis` briše nagradu.",
    responses={**R_404, **R_422},
)
def admin_set_prizes(
    body: AdminPrizesRequest,
    modul: str = MODUL_PATH,
    mesec: str = Query(description="GGGG-MM"),
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: LeaderboardService = Depends(get_leaderboard_service),
) -> AdminPrizesResponse:
    opisi = {n.pozicija: n.opis for n in body.nagrade}
    return AdminPrizesResponse(**service.admin_set_prizes(actor, modul.upper(), mesec, opisi))
