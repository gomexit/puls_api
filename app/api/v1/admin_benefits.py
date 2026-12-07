from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.portal_auth import require_portal_admin_or_hr
from app.models.korisnik import Korisnik
from app.schemas.benefit import (
    AdminBenefitCategoryListResponse,
    AdminBenefitCategoryOut,
    AdminBenefitCategoryRequest,
    AdminBenefitDetailOut,
    AdminBenefitListResponse,
    AdminBenefitOut,
    AdminBenefitPartnerListResponse,
    AdminBenefitPartnerOut,
    AdminBenefitPartnerRequest,
    AdminBenefitRequest,
)
from app.schemas.common import ErrorResponse
from app.services.benefit_admin_service import BenefitAdminService

router = APIRouter(prefix="/admin/benefits", tags=["Admin Moje pogodnosti"])
categories_router = APIRouter(prefix="/admin/benefit-categories", tags=["Admin Moje pogodnosti"])

R_404 = {404: {"model": ErrorResponse, "description": "`BENEFIT_NOT_FOUND`."}}
R_CAT_404 = {404: {"model": ErrorResponse, "description": "`BENEFIT_CATEGORY_NOT_FOUND`."}}
R_PAR_404 = {
    404: {
        "model": ErrorResponse,
        "description": "`BENEFIT_NOT_FOUND`, `BENEFIT_PARTNER_NOT_FOUND` ili `BENEFIT_CATEGORY_NOT_FOUND`.",
    }
}
R_409 = {409: {"model": ErrorResponse, "description": "`BENEFIT_CATEGORY_ALREADY_EXISTS`."}}
R_422 = {422: {"model": ErrorResponse, "description": "`VALIDATION_ERROR` - neispravni podaci."}}


def get_benefit_admin_service(db: Session = Depends(get_db)) -> BenefitAdminService:
    return BenefitAdminService(db)


# ================================================================ pogodnosti
@router.get("", response_model=AdminBenefitListResponse, summary="Lista pogodnosti (i neaktivne)")
def list_benefits(
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitListResponse:
    return AdminBenefitListResponse(items=[AdminBenefitOut(**b) for b in service.list_benefits()])


@router.post(
    "",
    response_model=AdminBenefitOut,
    status_code=status.HTTP_201_CREATED,
    summary="Nova pogodnost",
    description="Za pomoć se upisuje služba i broj telefona (bez imena zaposlenih).",
    responses={**R_422},
)
def create_benefit(
    payload: AdminBenefitRequest,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitOut:
    return AdminBenefitOut(**service.create_benefit(actor, payload.model_dump()))


@router.get("/{pogodnost_id}", response_model=AdminBenefitDetailOut, summary="Pogodnost sa svim partnerima",
            responses={**R_404})
def get_benefit(
    pogodnost_id: int,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitDetailOut:
    return AdminBenefitDetailOut(**service.get_benefit(pogodnost_id))


@router.put(
    "/{pogodnost_id}",
    response_model=AdminBenefitOut,
    summary="Izmena pogodnosti",
    description="Šalju se sva polja. `aktivna=false` sklanja pogodnost iz aplikacije. Identična izmena je no-op.",
    responses={**R_404, **R_422},
)
def update_benefit(
    pogodnost_id: int,
    payload: AdminBenefitRequest,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitOut:
    return AdminBenefitOut(**service.update_benefit(actor, pogodnost_id, payload.model_dump()))


# ================================================================== partneri
@router.get("/{pogodnost_id}/partners", response_model=AdminBenefitPartnerListResponse,
            summary="Partneri pogodnosti", description="Filter `aktivan` je opcion.", responses={**R_404})
def list_partners(
    pogodnost_id: int,
    aktivan: bool | None = Query(default=None),
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitPartnerListResponse:
    return AdminBenefitPartnerListResponse(
        items=[AdminBenefitPartnerOut(**x) for x in service.list_partners(pogodnost_id, aktivan)]
    )


@router.post(
    "/{pogodnost_id}/partners",
    response_model=AdminBenefitPartnerOut,
    status_code=status.HTTP_201_CREATED,
    summary="Novi partner",
    description="Jedan partner = jedna lokacija. Kad nema jedne adrese, upiši `napomena` (npr. „U svim radnjama“).",
    responses={**R_PAR_404, **R_422},
)
def create_partner(
    pogodnost_id: int,
    payload: AdminBenefitPartnerRequest,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitPartnerOut:
    return AdminBenefitPartnerOut(**service.create_partner(actor, pogodnost_id, payload.model_dump()))


@router.put(
    "/{pogodnost_id}/partners/{partner_id}",
    response_model=AdminBenefitPartnerOut,
    summary="Izmena partnera",
    description="Šalju se sva polja. Brisanja nema: `aktivan=false` sklanja partnera iz aplikacije.",
    responses={**R_PAR_404, **R_422},
)
def update_partner(
    pogodnost_id: int,
    partner_id: int,
    payload: AdminBenefitPartnerRequest,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitPartnerOut:
    return AdminBenefitPartnerOut(**service.update_partner(actor, pogodnost_id, partner_id, payload.model_dump()))


# ================================================================ kategorije
@categories_router.get("", response_model=AdminBenefitCategoryListResponse, summary="Šifarnik kategorija partnera")
def list_categories(
    aktivna: bool | None = Query(default=None),
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitCategoryListResponse:
    return AdminBenefitCategoryListResponse(items=[AdminBenefitCategoryOut(**k) for k in service.list_categories(aktivna)])


@categories_router.post(
    "",
    response_model=AdminBenefitCategoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Nova kategorija",
    description="Naziv je jedinstven. Brisanja nema - isključuje se sa `aktivna=false`.",
    responses={**R_409, **R_422},
)
def create_category(
    payload: AdminBenefitCategoryRequest,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitCategoryOut:
    return AdminBenefitCategoryOut(**service.create_category(actor, payload.naziv, payload.redosled, payload.aktivna))


@categories_router.put(
    "/{kategorija_id}",
    response_model=AdminBenefitCategoryOut,
    summary="Izmena kategorije",
    description="Menja naziv, redosled i aktivnost. Neaktivna kategorija i njeni partneri se ne vide u aplikaciji.",
    responses={**R_CAT_404, **R_409, **R_422},
)
def update_category(
    kategorija_id: int,
    payload: AdminBenefitCategoryRequest,
    actor: Korisnik = Depends(require_portal_admin_or_hr),
    service: BenefitAdminService = Depends(get_benefit_admin_service),
) -> AdminBenefitCategoryOut:
    return AdminBenefitCategoryOut(
        **service.update_category(actor, kategorija_id, payload.naziv, payload.redosled, payload.aktivna)
    )
