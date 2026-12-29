"""What the CSV template contains, and what its columns mean."""

from collections.abc import Mapping
from dataclasses import dataclass

EXAMPLE_SOURCE = "Création originale"
_ORIGIN = {
    "source": EXAMPLE_SOURCE,
    "licence": "Contenu original du site",
    "attribution": "Question écrite par un enseignant",
}

# One question of each type. The import recognises and skips them, so they may stay in the file.
EXAMPLES: tuple[Mapping[str, str], ...] = (
    {
        "type": "qcm",
        "niveau": "A1",
        "theme": "Être et avoir",
        "enonce": "Exemple : Nous ___ en classe.",
        "choix_1": "est",
        "choix_2": "sommes",
        "choix_3": "êtes",
        "choix_4": "sont",
        "reponse": "2",
        "explication": "Avec « nous », le verbe « être » s'écrit « sommes ».",
        "duree": "20",
        **_ORIGIN,
    },
    {
        "type": "qcm_image",
        "niveau": "A1",
        "theme": "Nourriture",
        "enonce": "Exemple : Où est la pomme ?",
        "choix_1": "tomate",
        "choix_2": "carotte",
        "choix_3": "banane",
        "choix_4": "pomme",
        "reponse": "4",
        **_ORIGIN,
    },
    {
        "type": "texte",
        "niveau": "A2",
        "theme": "Adjectifs",
        "enonce": "Exemple : Écrivez le contraire de « grand ».",
        "reponse": "petit|petite",
        "accents_stricts": "non",
        "duree": "30",
        **_ORIGIN,
    },
    {
        "type": "ordre",
        "niveau": "A1",
        "theme": "Présent",
        "enonce": "Exemple : Remets les mots dans le bon ordre.",
        "reponse": "Je|travaille|à|Genève.",
        "duree": "40",
        **_ORIGIN,
    },
)


@dataclass(frozen=True)
class ColumnHelp:
    columns: tuple[str, ...]
    text: str
    example: str

    @property
    def name(self) -> str:
        return " à ".join((self.columns[0], self.columns[-1])[: len(self.columns)])


@dataclass(frozen=True)
class ColumnGroup:
    title: str
    columns: tuple[ColumnHelp, ...]


def _help(name: str, text: str, example: str) -> ColumnHelp:
    return ColumnHelp((name,), text, example)


COLUMN_GROUPS = (
    ColumnGroup(
        "À remplir toujours",
        (
            _help(
                "type",
                "La forme de la question : qcm (choix de textes), qcm_image (choix d'images), "
                "texte (réponse écrite) ou ordre (mots à ranger).",
                "qcm",
            ),
            _help("niveau", "Le niveau de français : A1, A2, B1, B2 ou C1.", "A1"),
            _help("theme", "Le nom exact d'un thème du site. La liste est plus bas.", "Articles"),
            _help("enonce", "La question que les élèves lisent.", "Nous ___ en classe."),
            _help(
                "reponse",
                "Pour qcm et qcm_image : le numéro du bon choix. Pour texte : les réponses "
                "acceptées, séparées par une barre « | ». Pour ordre : les mots dans le bon "
                "ordre, séparés par « | ».",
                "2, ou petit|petite, ou Je|travaille|ici.",
            ),
            _help("source", "D'où vient la question. La liste est plus bas.", EXAMPLE_SOURCE),
            _help(
                "licence",
                "Le droit d'utiliser le contenu. Pour vos propres questions, recopiez l'exemple.",
                _ORIGIN["licence"],
            ),
            _help(
                "attribution",
                "Qui a écrit la question. Ce texte est public : votre nom n'est pas nécessaire.",
                _ORIGIN["attribution"],
            ),
        ),
    ),
    ColumnGroup(
        "Selon le type de question",
        (
            ColumnHelp(
                ("choix_1", "choix_2", "choix_3", "choix_4"),
                "Pour qcm : de deux à quatre textes. Pour qcm_image : quatre noms d'images de la "
                "médiathèque. Pour texte et ordre : laissez vide.",
                "sommes",
            ),
            _help(
                "accents_stricts",
                "Pour texte seulement. Écrivez oui si une faute d'accent doit être fausse, par "
                "exemple pour « ou » et « où ». Vide veut dire non.",
                "non",
            ),
        ),
    ),
    ColumnGroup(
        "Facultatif : la case peut rester vide",
        (
            _help(
                "explication",
                "Une phrase courte, affichée après la réponse.",
                "Avec « nous », on écrit « sommes ».",
            ),
            _help("duree", "Le temps pour répondre, de 5 à 120 secondes. Vide veut dire 20.", "20"),
            _help(
                "image",
                "Le nom d'une image de la médiathèque. Sans image, le dessin du thème s'affiche.",
                "pomme",
            ),
            _help("audio", "Le nom d'un fichier audio de la médiathèque.", "dialogue-gare"),
            _help(
                "url_source",
                "L'adresse web du contenu, si la question vient d'un autre site. "
                "Vide pour vos propres questions.",
                "https://…",
            ),
            _help(
                "modifiee",
                "Écrivez oui si vous avez changé un contenu pris ailleurs. Vide veut dire non.",
                "non",
            ),
            _help(
                "id_externe",
                "Un numéro à vous, pour retrouver la question dans votre fichier.",
                "MA-001",
            ),
        ),
    ),
)
