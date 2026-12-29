"""The complete correct sentence after an answer."""

import re
from pathlib import Path

import pytest
from django.conf import settings

from apps.questions.domain import csv_file
from apps.questions.domain.csv_question import parse_question
from apps.questions.domain.drafts import Kind
from apps.questions.domain.full_sentence import complete
from tests.factories import make_draft

BANK = settings.BASE_DIR / "content" / "questions"


def fill(statement: str, *answers: str, given: str = "") -> str:
    draft = make_draft(kind=Kind.TEXTE, statement=statement, choices=(), answers=answers)
    return str(complete(draft, given))


@pytest.mark.parametrize(
    ("statement", "answer", "expected"),
    [
        ("Je ___ là.", "suis", "Je suis là."),
        ("Complète avec un mot : Je ___ là.", "suis", "Je suis là."),
        ("Mets « petit » au féminin : une ___ rue.", "petite", "une petite rue."),
        ("Mets un pull : tu ___ froid.", "as", "Mets un pull : tu as froid."),
        ("Mets le verbe au futur : Je (partir) ___ demain.", "partirai", "Je partirai demain."),
        ("___ avion part.", "L'", "L'avion part."),
        ("___ es-tu ? — Ici.", "où", "Où es-tu ? — Ici."),
        ("Il dit : ___.", "Viens !", "Il dit : Viens !"),
        ("recruter → le ___", "recrutement", "recruter → le recrutement"),
    ],
)
def test_the_gap_is_filled(statement: str, answer: str, expected: str) -> None:
    assert fill(statement, answer) == expected


def test_the_answer_of_the_person_is_kept_when_it_is_right() -> None:
    assert fill("Le ___.", "salon", "séjour") == "Le salon."
    assert fill("Le ___.", "salon", "séjour", given="Séjour") == "Le séjour."
    assert fill("Le ___.", "salon", "séjour", given="sejour") == "Le séjour."
    assert fill("Le ___.", "salon", "séjour", given="four") == "Le salon."


def test_other_types() -> None:
    order = make_draft(kind=Kind.ORDRE, choices=(), answers=("Je", "suis", "là."))
    assert str(complete(order)) == "Je suis là."
    assert str(complete(make_draft(statement="Voici ___."))) == "Voici Choix B."
    assert complete(make_draft(statement="Quel mot est juste ?")) is None
    assert complete(make_draft(statement="Un ___ et un ___.")) is None


@pytest.mark.skipif(not BANK.exists(), reason="The public copy has no question bank.")
def test_every_official_question_gives_a_clean_sentence() -> None:
    count = 0
    for path in sorted(
        [*BANK.glob("*.csv"), Path(settings.BASE_DIR) / "questions_francais_A1_B1.csv"]
    ):
        for row in csv_file.read_rows(csv_file.decode(path.read_bytes())):
            parsed, _ = parse_question(row.values)
            assert parsed
            sentence = complete(parsed.draft)
            if sentence is None:
                assert "___" not in parsed.draft.statement
                continue
            count += 1
            text = str(sentence)
            assert not re.search(r"_|  |\.\.(?!\.)|\b(?:Complète|Mets le verbe)\b|\s[.,]", text), (
                text
            )
            # No « je aurais » and no « l'maison ».
            assert not re.search(r"\b(?:je|de|que|ne|me|te|se) $", sentence.before) or not re.match(
                "[aeiouéèêâî]", sentence.answer
            ), text
    assert count > 1700
