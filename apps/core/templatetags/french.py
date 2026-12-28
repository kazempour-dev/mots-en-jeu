from django import template

register = template.Library()


@register.filter
def pluriel(count: int, endings: str = ",s") -> str:
    """Like `pluralize`, but zero is singular in French."""
    singular, plural = endings.split(",")
    return plural if count > 1 else singular
