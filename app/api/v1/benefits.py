from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_ready_user
from app.models.korisnik import Korisnik
from app.schemas.benefit import BenefitDetailOut, BenefitListResponse, BenefitSummaryOut
from app.schemas.common import ErrorResponse
from app.services.benefit_service import BenefitService

router = APIRouter(prefix="/benefits", tags=["Moje pogodnosti"])

R_404 = {404: {"model": ErrorResponse, "description": "`BENEFIT_NOT_AVAILABLE` - modul nije uključen za mene."}}
R_D404 = {404: {"model": ErrorResponse, "description": "`BENEFIT_NOT_AVAILABLE` ili `BENEFIT_NOT_FOUND`."}}


def get_benefit_service(db: Session = Depends(get_db)) -> BenefitService:
    return BenefitService(db)


@router.get(
    "",
    response_model=BenefitListResponse,
    summary="Moje pogodnosti",
    description="Aktivne pogodnosti (za sada Administrativna zabrana) sa brojem partnera.",
    responses={**R_404},
)
def list_benefits(
    korisnik: Korisnik = Depends(get_current_ready_user),
    service: BenefitService = Depends(get_benefit_service),
) -> BenefitListResponse:
    return BenefitListResponse(items=[BenefitSummaryOut(**b) for b in service.list(korisnik)])


@router.get(
    "/{pogodnost_id}",
    response_model=BenefitDetailOut,
    summary="Pogodnost sa partnerima",
    description="Pravila, kontakt službe za pomoć i aktivni partneri grupisani po kategorijama.",
    responses={**R_D404},
)
def benefit_detail(
    pogodnost_id: int,
    korisnik: Korisnik = Depends(get_current_ready_user),
    service: BenefitService = Depends(get_benefit_service),
) -> BenefitDetailOut:
    return BenefitDetailOut(**service.detail(korisnik, pogodnost_id))
