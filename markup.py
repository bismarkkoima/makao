"""Safe HTML: every value is escaped unless it is already Html."""
import re


class Html(str):
    """Text that is already safe to put in a page."""


def html(template, **values):
    """Fill {name} slots."""
    def fill(match):
        value = values[match.group(1)]
        if isinstance(value, Html):
            return value
        if isinstance(value, (list, tuple)):
            return "".join(value)
        return (str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace('"', "&quot;").replace("'", "&#39;"))
    return Html(re.sub(r"\{(\w+)\}", fill, template))


NONE = Html("")
