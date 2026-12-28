from django.db.models import QuerySet

from apps.accounts.models import User
from apps.classrooms.models import Classroom


def visible_classrooms(user: User) -> QuerySet[Classroom]:
    classrooms = Classroom.objects.select_related("teacher")
    return classrooms if user.is_admin else classrooms.filter(teacher=user)


def classrooms_taught_by(teacher: User) -> QuerySet[Classroom]:
    return Classroom.objects.filter(teacher=teacher)
