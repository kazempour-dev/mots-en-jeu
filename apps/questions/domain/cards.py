"""How a level and a topic look on the cards where people choose them.

Vocabulary has a drawing, made by `scripts/make_card_pictures.py`. Grammar has a cover made of
real words, set in the font of the site, because a word says more than a picture there.
"""

import unicodedata
from dataclasses import dataclass
from enum import StrEnum

TONES = 5
_LONG_LINE = 9
_SHORT_LINE = 4


class Group(StrEnum):
    VOCABULARY = "Vocabulaire"
    GRAMMAR = "Grammaire"
    # Topics added later by an administrator, until they get a card here.
    OTHER = "Autres thèmes"


@dataclass(frozen=True)
class LevelCard:
    level: str
    title: str
    example: str

    @property
    def picture(self) -> str:
        return f"img/cartes/{self.level.lower()}.svg"


@dataclass(frozen=True)
class TopicCard:
    group: Group
    example: str = ""
    # The name of a drawing in `static/img/cartes/`, or the lines of a cover.
    drawing: str = ""
    lines: tuple[str, ...] = ()
    # The colours of the cover, from 1 to `TONES`.
    tone: int = 1

    @property
    def picture(self) -> str:
        return f"img/cartes/{self.drawing}.svg" if self.drawing else ""

    @property
    def size(self) -> str:
        """Short words are written larger, so that every cover is well filled."""
        longest = max(map(len, self.lines), default=0)
        if len(self.lines) > 2:
            return "tall"
        if longest <= _SHORT_LINE:
            return "short"
        return "long" if longest >= _LONG_LINE else "medium"


LEVEL_CARDS = (
    LevelCard("A1", "Je débute", "Bonjour, je m'appelle Lina."),
    LevelCard("A2", "Je me débrouille", "Hier, j'ai visité un appartement."),
    LevelCard("B1", "Je suis à l'aise", "Si j'avais le temps, je viendrais."),
)

_DRAWN = {
    "Famille": ("famille", "ma tante, mon cousin"),
    "Nourriture": ("nourriture", "du pain et du fromage"),
    "Nombres et heure": ("nombres-et-heure", "Il est midi et demi."),
    "Logement": ("logement", "le loyer, le balcon"),
    "Santé": ("sante", "J'ai mal au dos."),
    "Voyages et transports": ("voyages-et-transports", "un aller-retour"),
    "Environnement": ("environnement", "trier ses déchets"),
    "Travail": ("travail", "un entretien d'embauche"),
}
_WRITTEN = {
    "Adjectifs": (("petit", "petite"), "une petite rue"),
    "Articles": (("le", "la", "les"), "le pain, la rue"),
    "Être et avoir": (("je suis", "j'ai"), "Elle est là."),
    "Négation": (("ne…", "pas"), "Je ne sais pas."),
    "Possessifs": (("mon", "ma", "mes"), "ma sœur, mes amis"),
    "Présent": (("je parle", "tu parles"), "Nous parlons."),
    "Questions": (("où ?", "qui ?"), "Où habites-tu ?"),
    "Comparaison": (("plus…", "que"), "plus grand que moi"),
    "Futur": (("demain,", "j'irai"), "Je t'appellerai."),
    "Imparfait": (("avant,", "c'était"), "Il faisait froid."),
    "Lieux et prépositions": (("à", "dans", "chez"), "chez le médecin"),
    "Passé composé": (("j'ai", "mangé"), "Elle est partie."),
    "Pronoms compléments": (("le", "lui", "leur"), "Je lui parle."),
    "Quantités": (("un peu", "assez", "trop"), "un kilo de pommes"),
    "Conditionnel": (("je", "voudrais"), "J'aimerais venir."),
    "Connecteurs": (("donc", "mais", "car"), "Il pleut, donc je reste."),
    "Discours rapporté": (("il dit", "que…"), "Elle dit qu'elle vient."),
    "Hypothèse avec si": (("si…",), "Si tu veux, on y va."),
    "Plus-que-parfait": (("j'avais", "fini"), "Elle était déjà partie."),
    "Pronoms relatifs": (("qui", "que", "dont"), "le livre que je lis"),
    "Subjonctif": (("il faut", "que…"), "Il faut que tu viennes."),
    "Voix passive": (("est écrit", "par"), "Le pain est fait ici."),
}


def _all_cards() -> dict[str, TopicCard]:
    cards = {
        name: TopicCard(Group.VOCABULARY, example, drawing=drawing)
        for name, (drawing, example) in _DRAWN.items()
    }
    for number, (name, (lines, example)) in enumerate(_WRITTEN.items()):
        tone = number % TONES + 1
        cards[name] = TopicCard(Group.GRAMMAR, example, lines=lines, tone=tone)
    return cards


_CARDS = _all_cards()


def sorting_key(name: str) -> str:
    """French order: « Être » comes with the letter E."""
    letters = unicodedata.normalize("NFD", name.casefold())
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def find_card(name: str) -> TopicCard:
    """An administrator may rename or add a topic: it then gets a cover with its own name."""
    return _CARDS.get(name) or TopicCard(Group.OTHER, lines=(name,))
