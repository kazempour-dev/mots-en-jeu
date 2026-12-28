"""One good and one bad example for each type, shown beside the question form."""

from dataclasses import dataclass

from apps.questions.domain.drafts import Kind


@dataclass(frozen=True)
class Example:
    statement: str
    answers: str
    reason: str


@dataclass(frozen=True)
class Guidance:
    good: Example
    bad: Example


GUIDANCE = {
    Kind.QCM: Guidance(
        good=Example(
            "Complète : Hier, je ___ au marché.",
            "suis allé · vais · irai · aller",
            "« Hier » donne le temps. Une seule réponse est possible.",
        ),
        bad=Example(
            "Complète : Je ___ au marché.",
            "vais · suis allé · irai · allais",
            "Les quatre réponses sont justes : rien n'indique le temps.",
        ),
    ),
    Kind.QCM_IMAGE: Guidance(
        good=Example(
            "Quelle image montre une casserole ?",
            "casserole · poêle · bouilloire · assiette",
            "Quatre objets du même genre, faciles à reconnaître.",
        ),
        bad=Example(
            "Quelle image montre un objet de cuisine ?",
            "casserole · assiette · vélo · chien",
            "Deux images sont justes, et les deux autres sont trop faciles.",
        ),
    ),
    Kind.TEXTE: Guidance(
        good=Example(
            "Écris le contraire de « ouvert ».",
            "fermé",
            "Une réponse courte. Les autres formes acceptées vont sur leur propre ligne.",
        ),
        bad=Example(
            "Que fais-tu le matin ?",
            "je me lève",
            "Chaque élève peut répondre autrement : le site ne peut pas corriger.",
        ),
    ),
    Kind.ORDRE: Guidance(
        good=Example(
            "Remets les mots dans l'ordre.",
            "Je / ne / mange / pas / de viande.",
            "Un seul ordre est possible. La majuscule et le point aident.",
        ),
        bad=Example(
            "Remets les mots dans l'ordre.",
            "demain / je / travaille",
            "« Demain je travaille » et « Je travaille demain » sont justes tous les deux.",
        ),
    ),
}
