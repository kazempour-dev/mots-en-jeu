from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Q

FIRST_MONTH = 8
MIN_YEAR = 2020
MAX_YEAR = 2100


def current_school_year(today: date) -> int:
    """Return the year in which the current school year started, in August."""
    return today.year if today.month >= FIRST_MONTH else today.year - 1


def school_year_label(start: int) -> str:
    return f"{start}-{start + 1}"


class Classroom(models.Model):
    """A label for reports. It never contains a list of students."""

    name = models.CharField("nom de la classe", max_length=60)
    # The school year 2026-2027 is stored as 2026.
    start_year = models.PositiveSmallIntegerField("année scolaire")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="classrooms"
    )

    class Meta:
        verbose_name = "classe"
        ordering = ["-start_year", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["teacher", "start_year", "name"], name="classroom_unique_name_per_year"
            ),
            models.CheckConstraint(
                condition=Q(start_year__range=(MIN_YEAR, MAX_YEAR)), name="classroom_start_year"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.school_year})"

    @property
    def school_year(self) -> str:
        return school_year_label(self.start_year)
