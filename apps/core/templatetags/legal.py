import re

from django import template
from django.utils.html import format_html, format_html_join, urlize
from django.utils.safestring import SafeString, mark_safe

from apps.core.wording import keep_signs_together

register = template.Library()

HEADING_MARK = "## "

STRONG = re.compile(r"\*\*(.+?)\*\*")
GAP = '<span aria-hidden="true">_____</span><span class="visually-hidden">(mot à trouver)</span>'


@register.filter
def legal_text(value: str) -> SafeString:
    """Turn plain text into escaped paragraphs, with « ## » lines as headings."""
    value = keep_signs_together(value)
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    return format_html_join("\n", "{}", ((_render_line(line),) for line in lines))


def _render_line(line: str) -> SafeString:
    if line.startswith(HEADING_MARK):
        return format_html("<h2>{}</h2>", line.removeprefix(HEADING_MARK))
    # `urlize` escapes the text and links the addresses.
    return format_html("<p>{}</p>", mark_safe(urlize(line, autoescape=True)))  # noqa: S308


@register.filter
def strong(value: str) -> SafeString:
    """Escaped text, where « **word** » becomes bold and « ___ » a gap that can be heard."""
    parts = [
        # Every second part was between the marks.
        format_html("<strong>{}</strong>" if number % 2 else "{}", part)
        for number, part in enumerate(STRONG.split(keep_signs_together(value)))
    ]
    return mark_safe("".join(parts).replace("___", GAP))  # noqa: S308
