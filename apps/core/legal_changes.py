"""Change some sentences of the texts stored in the settings, for migrations only."""

from collections.abc import Sequence
from typing import Any

from django.utils import timezone

Changes = Sequence[tuple[str, str]]


def change_sentences(apps: Any, field: str, changes: Changes) -> None:
    """Replace each former sentence that is still there. What somebody rewrote stays."""
    for site in apps.get_model("core", "SiteSettings").objects.all():
        former = getattr(site, field)
        text = "\n".join(former.splitlines())
        for old, new in changes:
            text = text.replace(old, new)
        if text == "\n".join(former.splitlines()):
            continue
        setattr(site, field, text)
        fields = [field]
        if hasattr(site, f"{field}_changed_on"):
            setattr(site, f"{field}_changed_on", timezone.localdate())
            fields.append(f"{field}_changed_on")
        site.save(update_fields=fields)
