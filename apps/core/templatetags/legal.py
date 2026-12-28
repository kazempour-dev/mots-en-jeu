import re

from django import template
from django.utils.html import format_html, format_html_join, urlize
from django.utils.safestring import SafeString, mark_safe

register = template.Library()

HEADING_MARK = "## "
# French keeps these signs on the line of their word. Nobody types that space in a form.
SPACE_BEFORE_SIGN = re.compile(r" (?=[:;?!»](?:\s|$|[.,)]))|(?<=«) ")


@register.filter
def legal_text(value: str) -> SafeString:
    """Turn plain text into escaped paragraphs, with « ## » lines as headings."""
    value = SPACE_BEFORE_SIGN.sub("\N{NO-BREAK SPACE}", value)
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    return format_html_join("\n", "{}", ((_render_line(line),) for line in lines))


def _render_line(line: str) -> SafeString:
    if line.startswith(HEADING_MARK):
        return format_html("<h2>{}</h2>", line.removeprefix(HEADING_MARK))
    # `urlize` escapes the text and links the addresses.
    return format_html("<p>{}</p>", mark_safe(urlize(line, autoescape=True)))  # noqa: S308
