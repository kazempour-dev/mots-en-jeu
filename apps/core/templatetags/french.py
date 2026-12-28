import re

from django import template
from django.utils.html import conditional_escape
from django.utils.safestring import SafeString, mark_safe

register = template.Library()

GAP = re.compile(r"_{2,}")
GAP_HTML = '<span class="gap" role="img" aria-label="mot manquant"></span>'


@register.filter
def pluriel(count: int, endings: str = ",s") -> str:
    """Like `pluralize`, but zero is singular in French."""
    singular, plural = endings.split(",")
    return plural if count > 1 else singular


@register.filter
def trous(statement: str) -> SafeString:
    """Draw the missing words « ___ » of a statement as a line."""
    # The text is escaped first, and only our own fixed element is added to it.
    return mark_safe(GAP.sub(GAP_HTML, conditional_escape(statement)))  # noqa: S308
