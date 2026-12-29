from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.legal_defaults import ALLOWED_SITES, COMMUNITY_RULES

TOTAL_WEIGHT = 1000
SITE_NAME_TO_CHANGE = "Nom du site"
# The AGPL lets everybody who uses the site ask for its code.
SOURCE_CODE_URL = "https://github.com/kazempour-dev/mots-en-jeu"


class SiteSettings(models.Model):
    """The single row of settings that administrators edit."""

    SINGLETON_PK = 1

    site_name = models.CharField("nom du site", max_length=60, default=SITE_NAME_TO_CHANGE)
    responsible_name = models.CharField(
        "responsable du site",
        max_length=100,
        blank=True,
        help_text="Personne ou organisation, et ville. Ce nom est public : pages légales.",
    )
    contact_email = models.EmailField(
        "adresse de contact",
        blank=True,
        help_text="Cette adresse est publique : pages légales et bas de page.",
    )
    source_code_url = models.URLField(
        "adresse du code source",
        default=SOURCE_CODE_URL,
        help_text="Lien du bas de page. La licence AGPL demande de publier le code de ce site : "
        "si vous modifiez le code, indiquez l'adresse de votre version.",
    )
    host_name = models.CharField(
        "nom de l'hébergeur",
        max_length=100,
        blank=True,
        help_text="L'entreprise qui loue le serveur.",
    )
    host_address = models.CharField(
        "adresse de l'hébergeur",
        max_length=200,
        blank=True,
        help_text="Rue, code postal, ville et pays.",
    )
    server_country = models.CharField(
        "pays où se trouve le serveur",
        max_length=60,
        blank=True,
        help_text="Il peut être différent du pays de l'entreprise.",
    )
    mail_service_name = models.CharField(
        "nom du service d'e-mail",
        max_length=100,
        blank=True,
        help_text="L'entreprise qui envoie les invitations et les nouveaux mots de passe.",
    )
    mail_service_country = models.CharField("pays du service d'e-mail", max_length=60, blank=True)
    legal_notice = models.TextField(
        "mentions légales",
        blank=True,
        help_text="Commencez une ligne par « ## » pour créer un titre. "
        "Les mots entre accolades, comme « {hebergeur} », sont remplacés par vos informations.",
    )
    privacy_policy = models.TextField(
        "politique de confidentialité",
        blank=True,
        help_text="Commencez une ligne par « ## » pour créer un titre. "
        "Les mots entre accolades, comme « {jours} », sont remplacés par vos informations.",
    )
    legal_texts_reviewed = models.BooleanField(
        "textes légaux relus par une personne compétente",
        default=False,
        help_text="Tant que la case est vide, les pages légales affichent « Projet de texte ».",
    )
    # When the words that visitors read last changed, whatever setting changed them.
    legal_notice_changed_on = models.DateField(default=timezone.localdate, editable=False)
    privacy_policy_changed_on = models.DateField(default=timezone.localdate, editable=False)
    weight_base = models.PositiveSmallIntegerField(
        "points pour une bonne réponse",
        default=600,
        help_text="Les trois valeurs de score doivent totaliser 1000.",
    )
    weight_speed = models.PositiveSmallIntegerField("points pour la rapidité", default=250)
    weight_accuracy = models.PositiveSmallIntegerField("points pour la précision", default=150)
    nickname_retention_days = models.PositiveSmallIntegerField(
        "conservation des noms de joueur (jours)",
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text="Après ce délai, les noms de joueur des parties terminées sont remplacés "
        "par « Joueur 1 », « Joueur 2 », etc.",
    )
    registration_is_open = models.BooleanField(
        "inscriptions ouvertes",
        default=False,
        help_text="Toute personne de 16 ans ou plus peut alors créer un compte de membre. "
        "Seul le propriétaire du site change ce réglage.",
    )
    publishing_is_open = models.BooleanField(
        "nouvelles publications autorisées",
        default=True,
        help_text="Décochez pour tout arrêter d'un coup : questions, ressources, commentaires, "
        "corrections et votes. La lecture et les signalements restent possibles.",
    )
    items_first_week = models.PositiveSmallIntegerField(
        "publications par jour, la première semaine",
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    items_per_day = models.PositiveSmallIntegerField(
        "publications par jour, ensuite",
        default=10,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    allowed_sites = models.TextField(
        "sites autorisés pour les liens",
        default=ALLOWED_SITES,
        blank=True,
        help_text="Un nom de site par ligne, sans « https:// ». Ses sous-domaines sont acceptés.",
    )
    community_rules = models.TextField(
        "règles de la communauté",
        default=COMMUNITY_RULES,
        help_text="Commencez une ligne par « ## » pour créer un titre.",
    )
    community_texts_reviewed = models.BooleanField(
        "règles relues par une personne compétente",
        default=False,
        help_text="Tant que la case est vide, elles portent la mention « Projet de texte ».",
    )
    teacher_domains = models.TextField(
        "adresses des écoles",
        blank=True,
        help_text="Un domaine par ligne, sans « @ », par exemple « ecole.example ». Une personne "
        "avec une adresse de ce domaine exact reçoit l'accès enseignant sans vous demander. "
        "Attention : n'ajoutez jamais un domaine que des élèves utilisent aussi. Ils verraient "
        "les réponses des questions officielles.",
    )
    app_is_on = models.BooleanField(
        "application à installer",
        default=True,
        help_text="Le site garde alors ses styles et une page « Pas de connexion » sur chaque "
        "appareil. En cas de problème, décochez : les appareils les effacent à la visite "
        "suivante. L'icône reste, et le site fonctionne comme avant.",
    )
    # How many questions a person may ask for, see core/question_count.py.
    practice_min_questions = models.PositiveSmallIntegerField(
        "questions au minimum, en entraînement",
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    practice_max_questions = models.PositiveSmallIntegerField(
        "questions au maximum, en entraînement",
        default=100,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    game_min_questions = models.PositiveSmallIntegerField(
        "questions au minimum, dans un quiz automatique ou une partie",
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
        help_text="Un quiz plus court se joue quand même en entier.",
    )
    game_max_questions = models.PositiveSmallIntegerField(
        "questions au maximum, dans une partie",
        default=100,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    quiz_max_questions = models.PositiveSmallIntegerField(
        "questions au maximum, dans un quiz",
        default=100,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
        help_text="Les quiz déjà enregistrés gardent leurs questions.",
    )
    # The parties of members, who are not verified teachers.
    member_games_are_open = models.BooleanField(default=True, editable=False)
    member_running_games = models.PositiveSmallIntegerField(
        "parties en même temps, pour un membre",
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
    )
    member_games_per_day = models.PositiveSmallIntegerField(
        "parties par jour, pour un membre",
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )
    member_players = models.PositiveSmallIntegerField(
        "joueurs par partie, pour un membre",
        default=40,
        validators=[MinValueValidator(2), MaxValueValidator(200)],
        help_text="Un enseignant vérifié peut avoir 200 joueurs.",
    )
    # Games created without an account. Their limits are fixed, in `games/services/limits.py`.
    guest_games_are_open = models.BooleanField(default=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )

    class Meta:
        verbose_name = "réglages du site"
        verbose_name_plural = "réglages du site"
        constraints = [
            models.CheckConstraint(condition=Q(pk=1), name="site_settings_single_row"),
            models.CheckConstraint(
                condition=Q(
                    weight_base=TOTAL_WEIGHT - F("weight_speed") - F("weight_accuracy"),
                ),
                name="site_settings_weights_total",
                violation_error_message="Les trois valeurs de score doivent totaliser 1000.",
            ),
            models.CheckConstraint(
                condition=Q(nickname_retention_days__range=(1, 365)),
                name="site_settings_retention_range",
            ),
            models.CheckConstraint(
                condition=Q(
                    practice_min_questions__gte=1,
                    practice_max_questions__range=(F("practice_min_questions"), 100),
                    game_min_questions__gte=1,
                    game_max_questions__range=(F("game_min_questions"), 100),
                    quiz_max_questions__range=(F("game_min_questions"), 100),
                ),
                name="site_settings_question_counts",
                violation_error_message="Le minimum de questions dépasse le maximum.",
            ),
            models.CheckConstraint(
                condition=Q(items_first_week__range=(1, 100), items_per_day__range=(1, 100)),
                name="site_settings_publication_limits",
            ),
            models.CheckConstraint(
                condition=Q(
                    member_running_games__range=(1, 10),
                    member_games_per_day__range=(1, 100),
                    member_players__range=(2, 200),
                ),
                name="site_settings_member_limits",
            ),
        ]

    def __str__(self) -> str:
        return self.site_name


class BlockedWord(models.Model):
    """A word refused in student nicknames, stored in lower case."""

    word = models.CharField("mot", max_length=40, unique=True)

    class Meta:
        verbose_name = "mot interdit"
        verbose_name_plural = "mots interdits"
        ordering = ["word"]

    def __str__(self) -> str:
        return self.word
