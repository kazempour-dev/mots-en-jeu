"""A short name that a person recognises, from what a browser says about itself."""

# The first match wins: Edge and Opera also call themselves Chrome, and Chrome says Safari.
BROWSERS = (
    ("Edg", "Edge"),
    ("OPR/", "Opera"),
    ("SamsungBrowser", "Samsung Internet"),
    ("Firefox/", "Firefox"),
    ("FxiOS", "Firefox"),
    ("CriOS", "Chrome"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)
# An iPhone also says "like Mac OS X", and Android says "Linux".
SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("CrOS", "Chromebook"),
    ("Windows", "Windows"),
    ("Mac OS X", "Mac"),
    ("Linux", "Linux"),
)


def describe_browser(agent: str) -> str:
    browser = _first(BROWSERS, agent, "Navigateur")
    system = _first(SYSTEMS, agent, "")
    return f"{browser} sur {system}" if system else browser


def _first(names: tuple[tuple[str, str], ...], agent: str, default: str) -> str:
    return next((name for sign, name in names if sign in agent), default)
