from django import template

register = template.Library()


@register.simple_tag
def localised(category, language):
    """Category name in the visitor's language."""
    return category.localised_name(language) if category else ""


@register.filter
def percent_of(value, total):
    try:
        return round(100 * value / total) if total else 0
    except (TypeError, ZeroDivisionError):
        return 0
