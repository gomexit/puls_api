from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class PulsApiError(Exception):
    """Base exception for business-rule failures that map to a JSON error response."""

    code = "INTERNAL_ERROR"
    status_code = status.HTTP_400_BAD_REQUEST
    message = "Došlo je do greške."

    def __init__(self, message: str | None = None):
        self.message = message or self.message
        super().__init__(self.message)


class InvalidCredentialsError(PulsApiError):
    code = "INVALID_CREDENTIALS"
    status_code = status.HTTP_401_UNAUTHORIZED
    message = "Pogrešan platni broj ili lozinka."


class AccountInactiveError(PulsApiError):
    code = "ACCOUNT_INACTIVE"
    status_code = status.HTTP_403_FORBIDDEN
    message = "Nalog nije aktivan."


class AccountDisabledError(PulsApiError):
    code = "ACCOUNT_DISABLED"
    status_code = status.HTTP_403_FORBIDDEN
    message = "Nalog je onemogućen."


class AccountLockedError(PulsApiError):
    code = "ACCOUNT_LOCKED"
    status_code = status.HTTP_403_FORBIDDEN
    message = "Nalog je zaključan zbog previše neuspešnih pokušaja prijave."


class PasswordChangeRequiredError(PulsApiError):
    code = "PASSWORD_CHANGE_REQUIRED"
    status_code = status.HTTP_403_FORBIDDEN
    message = "Neophodna je promena lozinke."


class PhoneConfirmationRequiredError(PulsApiError):
    code = "PHONE_CONFIRMATION_REQUIRED"
    status_code = status.HTTP_403_FORBIDDEN
    message = "Neophodna je potvrda broja telefona."


class InvalidSessionError(PulsApiError):
    code = "INVALID_SESSION"
    status_code = status.HTTP_401_UNAUTHORIZED
    message = "Nevažeća sesija."


class SessionExpiredError(PulsApiError):
    code = "SESSION_EXPIRED"
    status_code = status.HTTP_401_UNAUTHORIZED
    message = "Sesija je istekla."


class InvalidResetCodeError(PulsApiError):
    code = "INVALID_RESET_CODE"
    status_code = status.HTTP_400_BAD_REQUEST
    message = "Neispravan kod za reset lozinke."


class ResetCodeExpiredError(PulsApiError):
    code = "RESET_CODE_EXPIRED"
    status_code = status.HTTP_400_BAD_REQUEST
    message = "Kod za reset lozinke je istekao."


class ValidationBusinessError(PulsApiError):
    code = "VALIDATION_ERROR"
    status_code = 422
    message = "Neispravni podaci."


class ForbiddenError(PulsApiError):
    code = "FORBIDDEN"
    status_code = status.HTTP_403_FORBIDDEN
    message = "Nemate pravo pristupa."


class InvalidServiceCredentialsError(PulsApiError):
    # Namerno generička poruka: ne otkriva da li servisni ključ nedostaje,
    # je pogrešan ili nije konfigurisan. Sam ključ se nikada ne loguje ni vraća.
    code = "INVALID_SERVICE_CREDENTIALS"
    status_code = status.HTTP_401_UNAUTHORIZED
    message = "Nevažeći servisni kredencijali."


# --- Modul IDEJE ---
class NoActiveIdeaCycleError(PulsApiError):
    code = "NO_ACTIVE_IDEA_CYCLE"
    status_code = status.HTTP_409_CONFLICT
    message = "Trenutno ne postoji aktivan ciklus za ideje."


class IdeaLimitReachedError(PulsApiError):
    code = "IDEA_LIMIT_REACHED"
    status_code = status.HTTP_409_CONFLICT
    message = "Dostigli ste maksimalan broj ideja za ovaj ciklus."


class IdeaNotFoundError(PulsApiError):
    code = "IDEA_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Ideja nije pronađena."


class IdeaEditNotAllowedError(PulsApiError):
    code = "IDEA_EDIT_NOT_ALLOWED"
    status_code = status.HTTP_409_CONFLICT
    message = "Izmena ove ideje trenutno nije dozvoljena."


class InvalidIdeaStatusTransitionError(PulsApiError):
    code = "INVALID_IDEA_STATUS_TRANSITION"
    status_code = status.HTTP_409_CONFLICT
    message = "Nedozvoljena promena statusa ideje."


class IdeaCycleNotFoundError(PulsApiError):
    code = "IDEA_CYCLE_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Ciklus ideja nije pronađen."


class InvalidIdeaCycleTransitionError(PulsApiError):
    code = "INVALID_IDEA_CYCLE_TRANSITION"
    status_code = status.HTTP_409_CONFLICT
    message = "Nedozvoljena promena statusa ciklusa."


class ActiveIdeaCycleAlreadyExistsError(PulsApiError):
    code = "ACTIVE_IDEA_CYCLE_ALREADY_EXISTS"
    status_code = status.HTTP_409_CONFLICT
    message = "Već postoji aktivan ciklus ideja."


# --- Modul ANKETE (employee) ---
class SurveyNotFoundError(PulsApiError):
    code = "SURVEY_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Anketa nije pronađena ili više nije dostupna."


class SurveyNotTargetedError(PulsApiError):
    code = "SURVEY_NOT_TARGETED"
    status_code = status.HTTP_403_FORBIDDEN
    message = "Ova anketa nije namenjena vama."


class SurveyNotActiveError(PulsApiError):
    code = "SURVEY_NOT_ACTIVE"
    status_code = status.HTTP_409_CONFLICT
    message = "Anketa više nije aktivna."


class SurveyAlreadySubmittedError(PulsApiError):
    code = "SURVEY_ALREADY_SUBMITTED"
    status_code = status.HTTP_409_CONFLICT
    message = "Već ste predali odgovore na ovu anketu."


# --- Modul ANKETE (admin) ---
class SurveyStructureLockedError(PulsApiError):
    code = "SURVEY_STRUCTURE_LOCKED"
    status_code = status.HTTP_409_CONFLICT
    message = "Struktura ankete više ne može da se menja."


class InvalidSurveyStatusTransitionError(PulsApiError):
    code = "INVALID_SURVEY_STATUS_TRANSITION"
    status_code = status.HTTP_409_CONFLICT
    message = "Nedozvoljena promena statusa ankete."


class SurveyTypeNotFoundError(PulsApiError):
    code = "SURVEY_TYPE_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Tip ankete nije pronađen."


class AnonymousSurveyResponsesNotAvailableError(PulsApiError):
    code = "ANONYMOUS_SURVEY_RESPONSES_NOT_AVAILABLE"
    status_code = status.HTTP_409_CONFLICT
    message = "Pojedinačni odgovori nisu dostupni za anonimnu anketu."


class SurveyAutomationNotAllowedForAnonymousError(PulsApiError):
    code = "SURVEY_AUTOMATION_NOT_ALLOWED_FOR_ANONYMOUS"
    status_code = 422
    message = "Automatska dodela nije dozvoljena za anonimnu anketu."


class SurveyAutomationConflictError(PulsApiError):
    code = "SURVEY_AUTOMATION_CONFLICT"
    status_code = status.HTTP_409_CONFLICT
    message = "Već postoji aktivno pravilo automatike za ovaj milestone."


# --- Modul OBAVESTENJA ---
class NotificationNotFoundError(PulsApiError):
    # Generička poruka: isti odgovor za nepostojeće, tuđe, neobjavljeno, buduće,
    # isteklo i arhivirano obaveštenje - ne otkriva postojanje tuđeg obaveštenja.
    code = "NOTIFICATION_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Obaveštenje nije pronađeno ili više nije dostupno."


class InvalidNotificationStatusTransitionError(PulsApiError):
    code = "INVALID_NOTIFICATION_STATUS_TRANSITION"
    status_code = status.HTTP_409_CONFLICT
    message = "Nedozvoljena promena statusa obaveštenja."


class NotificationEditNotAllowedError(PulsApiError):
    code = "NOTIFICATION_EDIT_NOT_ALLOWED"
    status_code = status.HTTP_409_CONFLICT
    message = "Izmena obaveštenja je dozvoljena samo dok je u statusu DRAFT."


class NotificationCategoryNotFoundError(PulsApiError):
    code = "NOTIFICATION_CATEGORY_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Kategorija obaveštenja nije pronađena."


class NotificationCategoryAlreadyExistsError(PulsApiError):
    code = "NOTIFICATION_CATEGORY_ALREADY_EXISTS"
    status_code = status.HTTP_409_CONFLICT
    message = "Kategorija obaveštenja sa ovom šifrom već postoji."


class PushTokenConflictError(PulsApiError):
    # Konkurentna registracija istog fizickog tokena/uredjaja pogodila je
    # UX_PUSH_TOKEN_AKTIVAN_HASH ili UX_PUSH_TOKEN_AKTIVAN_KOR. Bezbedno za retry.
    code = "PUSH_TOKEN_CONFLICT"
    status_code = status.HTTP_409_CONFLICT
    message = "Registracija push tokena nije uspela zbog istovremene izmene. Pokušajte ponovo."


class UserNotFoundError(PulsApiError):
    code = "USER_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Korisnik nije pronađen."


class AdminSelfActionNotAllowedError(PulsApiError):
    code = "ADMIN_SELF_ACTION_NOT_ALLOWED"
    status_code = status.HTTP_409_CONFLICT
    message = "Administrator ne može izvršiti ovu akciju nad sopstvenim nalogom."


class SmsDeliveryFailedError(PulsApiError):
    code = "SMS_DELIVERY_FAILED"
    status_code = status.HTTP_502_BAD_GATEWAY
    message = "Slanje SMS poruke nije uspelo. Lozinka nije promenjena."


class AuditLogNotFoundError(PulsApiError):
    code = "AUDIT_LOG_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Audit zapis nije pronađen."


class ConfigurationKeyNotAllowedError(PulsApiError):
    code = "CONFIGURATION_KEY_NOT_ALLOWED"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Ovaj konfiguracioni ključ nije dozvoljen."


# --- Modul ONBOARDING DOKUMENTI ---
class OnboardingDocumentNotFoundError(PulsApiError):
    # Generička poruka: isti odgovor za nepostojeći, DRAFT i ARCHIVED dokument kada ga
    # traži zaposleni - ne otkriva postojanje neobjavljenog dokumenta.
    code = "ONBOARDING_DOCUMENT_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Dokument nije pronađen ili više nije dostupan."


class InvalidPdfDocumentError(PulsApiError):
    code = "INVALID_PDF_DOCUMENT"
    status_code = 422
    message = "Fajl nije ispravan PDF dokument."


class PdfDocumentTooLargeError(PulsApiError):
    code = "PDF_DOCUMENT_TOO_LARGE"
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    message = "PDF dokument je veći od dozvoljene veličine."


class InvalidOnboardingDocumentStatusError(PulsApiError):
    code = "INVALID_ONBOARDING_DOCUMENT_STATUS"
    status_code = 422
    message = "Nepoznat status dokumenta."


class OnboardingDocumentArchivedError(PulsApiError):
    code = "ONBOARDING_DOCUMENT_ARCHIVED"
    status_code = status.HTTP_409_CONFLICT
    message = "Arhiviran dokument se više ne može menjati."


class OnboardingDocumentNotDraftError(PulsApiError):
    code = "ONBOARDING_DOCUMENT_NOT_DRAFT"
    status_code = status.HTTP_409_CONFLICT
    message = "PDF sadržaj može da se zameni samo dok je dokument u statusu DRAFT."


# --- Modul SLIKE (faza 0) ---
class ImageNotFoundError(PulsApiError):
    # Isti odgovor za nepostojecu i arhiviranu sliku kada je trazi zaposleni.
    code = "IMAGE_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Slika nije pronađena ili više nije dostupna."


class InvalidImageError(PulsApiError):
    code = "INVALID_IMAGE"
    status_code = 422
    message = "Fajl nije ispravna slika."


class ImageTooLargeError(PulsApiError):
    code = "IMAGE_TOO_LARGE"
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    message = "Slika je veća od dozvoljene veličine."


class InvalidImageStatusError(PulsApiError):
    code = "INVALID_IMAGE_STATUS"
    status_code = 422
    message = "Nepoznat status slike."


class ImageArchivedError(PulsApiError):
    code = "IMAGE_ARCHIVED"
    status_code = status.HTTP_409_CONFLICT
    message = "Arhivirana slika se više ne može menjati."


# --- Modul PULS IZAZOV (kviz) ---
class QuizNotFoundError(PulsApiError):
    # Isti odgovor za nepostojeci kviz i kviz koji zaposleni ne vidi.
    code = "QUIZ_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Kviz nije pronađen ili nije dostupan."


class QuizCategoryNotFoundError(PulsApiError):
    code = "QUIZ_CATEGORY_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Kategorija pitanja nije pronađena."


class QuizCategoryAlreadyExistsError(PulsApiError):
    code = "QUIZ_CATEGORY_ALREADY_EXISTS"
    status_code = status.HTTP_409_CONFLICT
    message = "Kategorija sa ovom šifrom već postoji."


class InvalidQuizStatusError(PulsApiError):
    code = "INVALID_QUIZ_STATUS"
    status_code = 422
    message = "Nepoznat status kviza."


class InvalidQuizStatusTransitionError(PulsApiError):
    code = "INVALID_QUIZ_STATUS_TRANSITION"
    status_code = status.HTTP_409_CONFLICT
    message = "Ovaj prelaz statusa kviza nije dozvoljen."


class QuizLockedError(PulsApiError):
    code = "QUIZ_LOCKED"
    status_code = status.HTTP_409_CONFLICT
    message = "Objavljenom kvizu se menjaju samo naziv, opis i produženje roka."


class QuizArchivedError(PulsApiError):
    code = "QUIZ_ARCHIVED"
    status_code = status.HTTP_409_CONFLICT
    message = "Arhiviran kviz se više ne može menjati."


class QuizPeriodOverlapError(PulsApiError):
    code = "QUIZ_PERIOD_OVERLAP"
    status_code = status.HTTP_409_CONFLICT
    message = "Period se preklapa sa drugim objavljenim kvizom."


class QuizNotReadyError(PulsApiError):
    code = "QUIZ_NOT_READY"
    status_code = 422
    message = "Kviz nije spreman za objavu."


class QuizAlreadyPlayedError(PulsApiError):
    code = "QUIZ_ALREADY_PLAYED"
    status_code = status.HTTP_409_CONFLICT
    message = "Ovaj kviz ste već odigrali."


class QuizAttemptNotFoundError(PulsApiError):
    code = "QUIZ_ATTEMPT_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Pokušaj nije pronađen."


class QuizTimeExpiredError(PulsApiError):
    code = "QUIZ_TIME_EXPIRED"
    status_code = status.HTTP_409_CONFLICT
    message = "Vreme za kviz je isteklo."


class QuizAttemptFinishedError(PulsApiError):
    code = "QUIZ_ATTEMPT_FINISHED"
    status_code = status.HTTP_409_CONFLICT
    message = "Pokušaj je već završen."


class QuizAttemptInProgressError(PulsApiError):
    code = "QUIZ_ATTEMPT_IN_PROGRESS"
    status_code = status.HTTP_409_CONFLICT
    message = "Kviz je još u toku."


class QuizQuestionAlreadyAnsweredError(PulsApiError):
    code = "QUIZ_QUESTION_ALREADY_ANSWERED"
    status_code = status.HTTP_409_CONFLICT
    message = "Na ovo pitanje ste već odgovorili."


class InvalidQuizAnswerError(PulsApiError):
    code = "INVALID_QUIZ_ANSWER"
    status_code = 422
    message = "Pitanje ili odgovor ne pripadaju ovom kvizu."


# --- Modul GOMEX PUTANJA (igra) ---
class GameNotAvailableError(PulsApiError):
    code = "GAME_NOT_AVAILABLE"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Igra trenutno nije dostupna."


class GameNotStartedError(PulsApiError):
    code = "GAME_NOT_STARTED"
    status_code = status.HTTP_409_CONFLICT
    message = "Igra nije pokrenuta. Pokrenite današnji nivo."


class GameLevelExpiredError(PulsApiError):
    code = "GAME_LEVEL_EXPIRED"
    status_code = status.HTTP_409_CONFLICT
    message = "Ovaj nivo je istekao. Počinje novi dan, igrajte današnji nivo."


class GameInvalidPathError(PulsApiError):
    code = "GAME_INVALID_PATH"
    status_code = 422
    message = "Putanja nije ispravno rešenje."


class GameLevelLockedError(PulsApiError):
    code = "GAME_LEVEL_LOCKED"
    status_code = status.HTTP_409_CONFLICT
    message = "Ovaj nivo još nije otključan. Otključava se na svoj dan u mesecu."


# --- Mesecne RANG LISTE i dostignuca ---
class LeaderboardNotAvailableError(PulsApiError):
    code = "LEADERBOARD_NOT_AVAILABLE"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Rang lista trenutno nije dostupna."


class LeaderboardInvalidMonthError(PulsApiError):
    code = "LEADERBOARD_INVALID_MONTH"
    status_code = 422
    message = "Mesec mora biti u obliku GGGG-MM i ne sme biti u budućnosti."


class LeaderboardUserNotFoundError(PulsApiError):
    code = "LEADERBOARD_USER_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Zaposleni nije pronađen."


class KudosNotAvailableError(PulsApiError):
    code = "KUDOS_NOT_AVAILABLE"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Zahvalnice trenutno nisu dostupne."


class KudosNotFoundError(PulsApiError):
    code = "KUDOS_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Zahvalnica ne postoji."


class KudosSelfError(PulsApiError):
    code = "KUDOS_SELF"
    status_code = 422
    message = "Ne možete se zahvaliti sami sebi."


class KudosRecipientInvalidError(PulsApiError):
    code = "KUDOS_RECIPIENT_INVALID"
    status_code = 422
    message = "Ovom kolegi/koleginici trenutno ne možete poslati zahvalnicu."


class KudosInappropriateError(PulsApiError):
    code = "KUDOS_INAPPROPRIATE"
    status_code = 422
    message = "Tekst sadrži neprimerene reči. Izmenite ga i pošaljite ponovo."


class KudosDailyLimitError(PulsApiError):
    code = "KUDOS_DAILY_LIMIT"
    status_code = status.HTTP_409_CONFLICT
    message = "Danas ste poslali najviše zahvalnica. Pokušajte ponovo sutra."


class KudosCannotReportError(PulsApiError):
    code = "KUDOS_CANNOT_REPORT"
    status_code = 422
    message = "Ne možete prijaviti svoju zahvalnicu."


class KudosInvalidStatusError(PulsApiError):
    code = "INVALID_KUDOS_STATUS"
    status_code = 422
    message = "Nepoznat status zahvalnice."



class HrQuestionNotAvailableError(PulsApiError):
    code = "HR_QUESTION_NOT_AVAILABLE"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Pitaj HR trenutno nije dostupan."


class HrQuestionNotFoundError(PulsApiError):
    code = "HR_QUESTION_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Pitanje ne postoji."


class HrQuestionDailyLimitError(PulsApiError):
    code = "HR_QUESTION_DAILY_LIMIT"
    status_code = status.HTTP_409_CONFLICT
    message = "Danas ste poslali najviše pitanja. Pokušajte ponovo sutra."


class HrQuestionCategoryInvalidError(PulsApiError):
    code = "HR_QUESTION_CATEGORY_INVALID"
    status_code = 422
    message = "Izaberite kategoriju sa liste."


class HrQuestionFollowUpNotAllowedError(PulsApiError):
    code = "HR_QUESTION_FOLLOW_UP_NOT_ALLOWED"
    status_code = status.HTTP_409_CONFLICT
    message = "Na ovo pitanje više ne možete da odgovorite. Postavite novo pitanje."


class HrQuestionAnswerNotAllowedError(PulsApiError):
    code = "HR_QUESTION_ANSWER_NOT_ALLOWED"
    status_code = status.HTTP_409_CONFLICT
    message = "Pitanje ne čeka odgovor (već je odgovoreno ili zatvoreno)."


class HrQuestionInvalidStatusError(PulsApiError):
    code = "INVALID_HR_QUESTION_STATUS"
    status_code = 422
    message = "Nepoznat status pitanja."


class HrCategoryNotFoundError(PulsApiError):
    code = "HR_CATEGORY_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Kategorija ne postoji."


class HrCategoryAlreadyExistsError(PulsApiError):
    code = "HR_CATEGORY_ALREADY_EXISTS"
    status_code = status.HTTP_409_CONFLICT
    message = "Kategorija sa tom šifrom već postoji."


class HrFaqNotFoundError(PulsApiError):
    code = "HR_FAQ_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Često pitanje ne postoji."

class BenefitNotAvailableError(PulsApiError):
    code = "BENEFIT_NOT_AVAILABLE"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Moje pogodnosti trenutno nisu dostupne."


class BenefitNotFoundError(PulsApiError):
    code = "BENEFIT_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Pogodnost ne postoji."


class BenefitCategoryNotFoundError(PulsApiError):
    code = "BENEFIT_CATEGORY_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Kategorija ne postoji."


class BenefitCategoryAlreadyExistsError(PulsApiError):
    code = "BENEFIT_CATEGORY_ALREADY_EXISTS"
    status_code = status.HTTP_409_CONFLICT
    message = "Kategorija sa tim nazivom već postoji."


class BenefitPartnerNotFoundError(PulsApiError):
    code = "BENEFIT_PARTNER_NOT_FOUND"
    status_code = status.HTTP_404_NOT_FOUND
    message = "Partner ne postoji."


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(PulsApiError)
    async def handle_puls_api_error(request: Request, exc: PulsApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "Neispravni podaci u zahtevu."}},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        import logging

        logging.getLogger("puls.api").exception("Unhandled exception on %s", request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": {"code": "INTERNAL_ERROR", "message": "Došlo je do neočekivane greške."}},
        )
