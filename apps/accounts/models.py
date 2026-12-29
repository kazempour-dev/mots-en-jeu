from collections.abc import Mapping
from datetime import datetime
from typing import Any, ClassVar

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

# In the session once the code of the two-step login was checked.
TWO_STEPS_PASSED = "two_steps_passed"


class Role(models.TextChoices):
    CONTRIBUTOR = "contributor", "Membre"
    TEACHER = "teacher", "Enseignant"
    ADMIN = "admin", "Administrateur"
    OWNER = "owner", "Propriétaire"


class TwoStepMethod(models.TextChoices):
    APP = "app", "Application d'authentification"
    EMAIL = "email", "Code par e-mail"


ERASED_NAME = "Compte supprimé"
TEACHING_ROLES = (Role.TEACHER, Role.ADMIN, Role.OWNER)
ADMIN_ROLES = (Role.ADMIN, Role.OWNER)
# Members open their account alone, and the site has a single owner.
INVITED_ROLES = ((Role.TEACHER.value, Role.TEACHER.label), (Role.ADMIN.value, Role.ADMIN.label))


class UserManager(BaseUserManager["User"]):
    def create_user(
        self, email: str, name: str, password: str | None = None, role: str = Role.TEACHER
    ) -> "User":
        user = self.model(email=normalize_email(email), name=name.strip(), role=role)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, name: str, password: str | None = None) -> "User":
        """Used by the `createsuperuser` command. The first account is the owner of the site."""
        has_owner = self.filter(role=Role.OWNER).exists()
        return self.create_user(email, name, password, Role.ADMIN if has_owner else Role.OWNER)

    def get_by_natural_key(self, username: str | None) -> "User":
        return self.get(email=normalize_email(username or ""))


class User(AbstractBaseUser):
    email = models.EmailField(
        "adresse e-mail",
        unique=True,
        error_messages={"unique": "Un compte utilise déjà cette adresse e-mail."},
    )
    name = models.CharField("nom", max_length=100)
    role = models.CharField("rôle", max_length=11, choices=Role, default=Role.TEACHER)
    is_active = models.BooleanField("compte actif", default=True)
    created_at = models.DateTimeField("créé le", auto_now_add=True)
    # The key shared with the authenticator app. Used only once `two_steps_since` is set.
    totp_key = models.CharField(max_length=32, blank=True, editable=False)
    two_steps_since = models.DateTimeField("connexion en deux étapes depuis", null=True)
    two_steps_method = models.CharField(
        "méthode de la deuxième étape",
        max_length=5,
        choices=TwoStepMethod,
        default=TwoStepMethod.APP,
    )
    # The two-step login is suggested once, after the first login.
    two_steps_offered_at = models.DateTimeField(null=True, blank=True, editable=False)
    # When the guided tour was finished or skipped. Empty for a new teacher.
    tour_seen_at = models.DateTimeField(null=True, blank=True, editable=False)
    # Shown beside what this person writes for the community. Teachers choose it when they join.
    public_name = models.CharField("nom public", max_length=40, blank=True)
    # When the rules of the community were accepted.
    community_since = models.DateTimeField(null=True, blank=True, editable=False)
    # The person asked for the end of the account: name and address are gone for good.
    erased_at = models.DateTimeField(null=True, blank=True, editable=False)
    # The period of the last accepted code, so that nobody can use the same code again.
    totp_last_period = models.BigIntegerField(default=0, editable=False)

    objects: ClassVar[UserManager] = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        verbose_name = "utilisateur"
        ordering = ["name", "email"]
        constraints = [
            models.CheckConstraint(condition=Q(email=Lower("email")), name="user_email_lower_case"),
            models.CheckConstraint(condition=Q(role__in=Role.values), name="user_role_valid"),
            models.UniqueConstraint(
                fields=["role"], condition=Q(role="owner"), name="user_single_owner"
            ),
            models.CheckConstraint(
                condition=~Q(role="owner") | Q(is_active=True), name="user_owner_is_active"
            ),
            models.CheckConstraint(
                condition=Q(two_steps_since=None)
                | Q(two_steps_method=TwoStepMethod.EMAIL)
                | ~Q(totp_key=""),
                name="user_two_steps_has_key",
            ),
            models.CheckConstraint(
                condition=Q(two_steps_method__in=TwoStepMethod.values),
                name="user_two_steps_method_valid",
            ),
            models.CheckConstraint(
                condition=Q(two_steps_since=None)
                | Q(two_steps_method=TwoStepMethod.APP)
                | ~Q(role__in=ADMIN_ROLES),
                name="user_admin_uses_the_app",
            ),
            models.UniqueConstraint(
                Lower("public_name"), condition=~Q(public_name=""), name="user_public_name_once"
            ),
            models.CheckConstraint(
                condition=Q(community_since=None) | ~Q(public_name="") | Q(erased_at__isnull=False),
                name="user_community_has_public_name",
            ),
            models.CheckConstraint(
                condition=Q(erased_at=None) | Q(is_active=False, public_name=""),
                name="user_erased_is_closed",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_teacher(self) -> bool:
        return self.is_active and self.role in TEACHING_ROLES

    @property
    def is_admin(self) -> bool:
        return self.is_active and self.role in ADMIN_ROLES

    @property
    def is_owner(self) -> bool:
        return self.is_active and self.role == Role.OWNER

    @property
    def community_name(self) -> str:
        """The only thing that other people read about this account."""
        return ERASED_NAME if self.erased_at else self.public_name or "Membre"

    def has_passed_two_steps(self, session: Mapping[str, Any]) -> bool:
        """Whether this session may be used. Administrators have no choice."""
        if not self.is_admin and self.two_steps_since is None:
            return True
        return self.two_steps_since is not None and bool(session.get(TWO_STEPS_PASSED))

    # The three members below are the interface that Django admin expects.
    @property
    def is_staff(self) -> bool:
        return self.is_admin

    def has_perm(self, perm: str, obj: Any = None) -> bool:
        return self.is_admin

    def has_module_perms(self, app_label: str) -> bool:
        return self.is_admin


class Invitation(models.Model):
    email = models.EmailField("adresse e-mail")
    role = models.CharField("rôle", max_length=10, choices=INVITED_ROLES, default=Role.TEACHER)
    token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="sent_invitations"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    email_sent_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "invitation"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(email=Lower("email")), name="invitation_email_lower_case"
            ),
            models.CheckConstraint(
                condition=Q(role__in=["teacher", "admin"]), name="invitation_role_valid"
            ),
            models.UniqueConstraint(
                fields=["email"],
                condition=Q(used_at=None, cancelled_at=None),
                name="invitation_one_pending_per_email",
            ),
        ]

    def __str__(self) -> str:
        return self.email

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    def is_usable(self, now: datetime) -> bool:
        return self.used_at is None and self.cancelled_at is None and self.expires_at > now


class Registration(models.Model):
    """An account asked by a visitor. It exists only once the address is confirmed.

    Several may wait for the same address: nobody can cancel the one of somebody else.
    """

    email = models.EmailField()
    public_name = models.CharField(max_length=40)
    # Already hashed, exactly as in the account that it becomes.
    password = models.CharField(max_length=128)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        indexes = [models.Index(fields=["created_at"], name="registration_age")]
        constraints = [
            models.CheckConstraint(
                condition=Q(email=Lower("email")), name="registration_email_lower_case"
            ),
        ]

    def __str__(self) -> str:
        return self.email


class EmailChange(models.Model):
    """A new address of an account, waiting for the link sent to it."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="email_change")
    email = models.EmailField()
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(email=Lower("email")), name="email_change_lower_case"
            ),
        ]

    def __str__(self) -> str:
        return self.email


class RecoveryCode(models.Model):
    """Replaces the code of the app or of the email once."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="recovery_codes")
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "code_hash"], name="recovery_code_unique")
        ]

    def __str__(self) -> str:
        return f"Code de secours de {self.user}"


class TeacherRequest(models.Model):
    """A member says « Je suis enseignant ». The answer stays, so that nobody asks every day."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="teacher_requests")
    school = models.CharField("école", max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)
    is_accepted = models.BooleanField(null=True)
    # Empty when the address of the school was enough.
    decided_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=Q(decided_at=None), name="teacher_request_one_pending"
            ),
            models.CheckConstraint(
                condition=Q(decided_at=None, is_accepted=None)
                | Q(decided_at__isnull=False, is_accepted__isnull=False),
                name="teacher_request_decided_once",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} – {self.school}"


class EmailCode(models.Model):
    """The code of six digits sent by email: a single one for each account."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="email_code")
    code_hash = models.CharField(max_length=64)
    sent_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    tries = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(tries__lte=5), name="email_code_five_tries"),
        ]

    def __str__(self) -> str:
        return f"Code envoyé à {self.user}"


class TrustedDevice(models.Model):
    """A browser that skips the second step for 30 days, because its owner asked for it."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="trusted_devices")
    token_hash = models.CharField(max_length=64, unique=True)
    # What a person recognises, such as "Firefox sur Windows".
    name = models.CharField(max_length=60)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField()
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-used_at"]

    def __str__(self) -> str:
        return self.name


def normalize_email(email: str) -> str:
    return email.strip().lower()
