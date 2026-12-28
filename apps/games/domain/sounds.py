"""The files of `static/sounds/`, written by `scripts/compose_sounds.py`."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Track:
    file: str
    name: str
    mood: str


LOBBY_TRACKS = (
    Track("attente-calme", "Café du matin", "calme"),
    Track("attente-energique", "En route", "énergique"),
    Track("attente-joueuse", "Petit vélo", "joueuse"),
)
QUESTION_TRACKS = (
    Track("question-reflexion", "Réflexion", "une horloge et un marimba"),
    Track("question-fil", "Fil d'idées", "des cordes légères"),
    Track("question-chat", "À pas de chat", "une contrebasse et des doigts qui claquent"),
)
EFFECTS = (
    Track("compte", "Compte à rebours", ""),
    Track("depart", "Début de la question", ""),
    Track("tension", "Cinq dernières secondes", ""),
    Track("suspense", "Suspense", ""),
    Track("juste", "Bonne réponse", ""),
    Track("faux", "Réponse à revoir", ""),
    Track("serie", "Belle série et prix", ""),
    Track("classement", "Changement de rang", ""),
    Track("marche-3", "Troisième place", ""),
    Track("marche-2", "Deuxième place", ""),
    Track("marche-1", "Première place", ""),
    Track("podium", "Podium", ""),
    Track("objectif", "Objectif de la classe", ""),
)
FILES = [track.file for track in (*LOBBY_TRACKS, *QUESTION_TRACKS, *EFFECTS)]
