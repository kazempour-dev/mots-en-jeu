from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from apps.accounts.models import Invitation, User


class ReadOnlyAdmin(admin.ModelAdmin):
    """Accounts change only through the services, which protect the last administrator."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(User)
class UserAdmin(ReadOnlyAdmin):
    list_display = ["name", "email", "role", "is_active", "last_login"]
    list_filter = ["role", "is_active"]
    search_fields = ["name", "email"]
    exclude = ["password"]


@admin.register(Invitation)
class InvitationAdmin(ReadOnlyAdmin):
    list_display = ["email", "role", "created_at", "expires_at", "used_at", "cancelled_at"]
    exclude = ["token_hash"]
