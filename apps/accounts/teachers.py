"""Members who say that they teach. An address on the list of the owner, or a person, decides."""

from datetime import timedelta

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.emails import send_teacher_decision_email, send_teacher_request_email
from apps.accounts.models import Role, TeacherRequest, User
from apps.accounts.services import may_manage
from apps.core.errors import BusinessError
from apps.core.school_domains import is_listed
from apps.core.selectors import get_site_settings

# After a refusal, the owner is left in peace for some days.
WAIT_AFTER_REFUSAL = timedelta(days=7)


def has_school_address(email: str) -> bool:
    return is_listed(email, get_site_settings().teacher_domains.splitlines())


def pending_request(user: User) -> TeacherRequest | None:
    return TeacherRequest.objects.filter(user=user, decided_at=None).first()


def list_pending_requests() -> QuerySet[TeacherRequest]:
    waiting = TeacherRequest.objects.filter(decided_at=None, user__is_active=True)
    return waiting.select_related("user").order_by("created_at")


def ask_to_teach(user_id: int, school: str) -> bool:
    """Return True when the address is enough, False when somebody has to decide."""
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        if user.role != Role.CONTRIBUTOR:
            raise BusinessError("Votre compte a déjà les fonctions d'un enseignant.")
        if pending_request(user):
            raise BusinessError("Votre demande est déjà envoyée. Vous recevrez un e-mail.")
        refused = user.teacher_requests.filter(
            is_accepted=False, decided_at__gt=timezone.now() - WAIT_AFTER_REFUSAL
        )
        if refused.exists():
            raise BusinessError(
                "Votre dernière demande est récente. Réessayez dans quelques jours."
            )
        request = _record(user, school)
    if not request.is_accepted:
        send_teacher_request_email(request)
    return bool(request.is_accepted)


@transaction.atomic
def decide(request_id: int, *, accept: bool, by: User) -> TeacherRequest:
    request = (
        TeacherRequest.objects.select_for_update().filter(pk=request_id, decided_at=None).first()
    )
    if request is None:
        raise BusinessError("Cette demande a déjà une réponse.")
    user = User.objects.select_for_update().get(pk=request.user_id)
    if not may_manage(by, user):
        raise BusinessError("Vous ne pouvez pas décider pour ce compte.")
    request.is_accepted, request.decided_at, request.decided_by = accept, timezone.now(), by
    request.save(update_fields=["is_accepted", "decided_at", "decided_by"])
    # Only this step upwards: nobody becomes an administrator with a request.
    if accept and user.role == Role.CONTRIBUTOR:
        user.role = Role.TEACHER
        user.save(update_fields=["role"])
    transaction.on_commit(lambda: send_teacher_decision_email(user, is_accepted=accept))
    return request


def check_new_address(user: User) -> None:
    """The proof was the former address. Call this in the transaction that changes it."""
    if user.role == Role.TEACHER:
        former = user.teacher_requests.order_by("-created_at").first()
        school = former.school if former else ""
        user.role = Role.CONTRIBUTOR
        user.save(update_fields=["role"])
        TeacherRequest.objects.filter(user=user, decided_at=None).delete()
        request = _record(user, school)
        if not request.is_accepted:
            transaction.on_commit(lambda: send_teacher_request_email(request))


def _record(user: User, school: str) -> TeacherRequest:
    """Write the request down, and accept it at once for the address of a listed school."""
    is_proved = has_school_address(user.email)
    request = TeacherRequest.objects.create(
        user=user,
        school=school,
        is_accepted=True if is_proved else None,
        decided_at=timezone.now() if is_proved else None,
    )
    if is_proved:
        user.role = Role.TEACHER
        user.save(update_fields=["role"])
    return request
