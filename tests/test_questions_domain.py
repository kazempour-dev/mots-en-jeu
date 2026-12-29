import pytest

from apps.questions.domain import csv_file
from apps.questions.domain.csv_file import CsvFileError
from apps.questions.domain.csv_question import parse_question
from apps.questions.domain.drafts import Kind, Part, clean_sentence, clean_text, validate_draft
from apps.questions.domain.media_type import detect_audio
from tests.factories import make_csv, make_draft, make_row


def parts(**changes: object) -> set[Part]:
    return {error.part for error in validate_draft(make_draft(**changes))}


def test_clean_text_keeps_french_spaces() -> None:
    assert clean_text(" Ça  va\u00a0?\n") == "Ça va\u00a0?"
    assert clean_text("e\u0301te\u0301\x07") == "été"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, set()),
        ({"choices": ("A", "B", "C", "D"), "correct_choice": 4}, set()),
        ({"statement": ""}, {Part.STATEMENT}),
        ({"statement": "x" * 501}, {Part.STATEMENT}),
        ({"explanation": "x" * 1001}, {Part.EXPLANATION}),
        ({"time_limit": 4}, {Part.TIME_LIMIT}),
        ({"time_limit": 121}, {Part.TIME_LIMIT}),
        ({"choices": ("A",), "correct_choice": 1}, {Part.CHOICES}),
        ({"choices": ("A", "", "B"), "correct_choice": 1}, {Part.CHOICES}),
        ({"choices": ("A", "A")}, {Part.CHOICES}),
        ({"choices": ("A", "x" * 201)}, {Part.CHOICES}),
        ({"correct_choice": 3}, {Part.CORRECT_CHOICE}),
        ({"correct_choice": None}, {Part.CORRECT_CHOICE}),
    ],
)
def test_qcm_rules(changes: dict[str, object], expected: set[Part]) -> None:
    assert parts(**changes) == expected


@pytest.mark.parametrize(
    ("kind", "answers", "is_valid"),
    [
        (Kind.TEXTE, ("un",), True),
        (Kind.TEXTE, (), False),
        (Kind.TEXTE, ("un", ""), False),
        (Kind.TEXTE, ("a|b",), False),
        (Kind.TEXTE, ("x" * 201,), False),
        (Kind.ORDRE, ("Il", "dort."), True),
        (Kind.ORDRE, ("Il",), False),
        (Kind.ORDRE, ("Il", "Il"), False),
    ],
)
def test_answer_rules(kind: Kind, answers: tuple[str, ...], is_valid: bool) -> None:
    result = parts(kind=kind, choices=(), correct_choice=None, answers=answers)
    assert result == (set() if is_valid else {Part.ANSWERS})


def test_fingerprint_uses_type_statement_and_answer_only() -> None:
    reference = make_draft().fingerprint
    assert make_draft(explanation="autre", choices=("X", "Y")).fingerprint == reference
    assert make_draft(statement="Question  test\u00a01").fingerprint == reference
    assert make_draft(correct_choice=1).fingerprint != reference
    assert make_draft(statement="Question test 2").fingerprint != reference
    texte = {"choices": (), "correct_choice": None, "answers": ("a", "b")}
    ordre = make_draft(kind=Kind.ORDRE, **texte)
    assert make_draft(kind=Kind.TEXTE, **texte).fingerprint != ordre.fingerprint


def test_readable_solution() -> None:
    assert make_draft().readable_solution == "Choix B"
    assert make_draft(kind=Kind.TEXTE, answers=("a", "b")).readable_solution == "a ou b"
    assert make_draft(kind=Kind.ORDRE, answers=("Il", "dort.")).readable_solution == "Il dort."


@pytest.mark.parametrize("separator", [",", ";"])
@pytest.mark.parametrize("mark", ["", "\ufeff"])
def test_csv_formats(separator: str, mark: str) -> None:
    lines = [separator.join(csv_file.REQUIRED_COLUMNS), separator.join(["a"] * 8)]
    content = csv_file.decode((mark + "\r\n".join(lines)).encode())
    rows = csv_file.read_rows(content)
    assert rows[0].number == 2
    assert dict(rows[0].values) == dict.fromkeys(csv_file.REQUIRED_COLUMNS, "a")


HEADER = ";".join(csv_file.REQUIRED_COLUMNS)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("é".encode("latin-1"), "UTF-8"),
        (b"a\0b", "pas un fichier CSV"),
        (b"x" * (csv_file.MAX_BYTES + 1), "5 Mo"),
        (b"", "Colonnes manquantes"),
        (b"type;niveau", "Colonnes manquantes : theme"),
        (f"{HEADER};inconnue".encode(), "Colonnes inconnues : inconnue"),
        (f"{HEADER};type".encode(), "deux fois"),
        (HEADER.encode(), "aucune question"),
        (b"PK\x03\x04", "fichier de tableur"),
        (f'{HEADER}\n"a"b;c'.encode(), "mal formé"),
        ((HEADER + "\na" * (csv_file.MAX_ROWS + 1)).encode(), "5000 lignes"),
    ],
)
def test_unusable_files(data: bytes, message: str) -> None:
    with pytest.raises(CsvFileError, match=message):
        csv_file.read_rows(csv_file.decode(data))


def test_row_numbers_match_a_spreadsheet() -> None:
    content = f'{HEADER}\n"deux\nlignes";b;c;d;e;f;g;h\n;;;;;;;\nx;b'
    first, second = csv_file.read_rows(content)
    assert (first.number, first.errors) == (2, ())
    assert second.number == 4
    assert "2 cellules au lieu de 8" in str(second.errors[0])


def test_written_file_can_be_read_again() -> None:
    row = make_row(enonce='Virgule, point-virgule ; et "guillemets"')
    rows = csv_file.read_rows(csv_file.decode(make_csv(row)))
    assert rows[0].values["enonce"] == row["enonce"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"type": "vrai"}, "type"),
        ({"niveau": "C2"}, "niveau"),
        ({"theme": ""}, "theme : la case est vide"),
        ({"licence": ""}, "licence : la case est vide"),
        ({"enonce": ""}, "enonce"),
        ({"reponse": "3"}, "reponse"),
        ({"reponse": "²"}, "reponse"),
        ({"accents_stricts": "peut-être"}, "accents_stricts"),
        ({"modifiee": "x"}, "modifiee"),
        ({"duree": "vingt"}, "duree"),
        ({"duree": "300"}, "duree"),
        ({"type": "texte", "reponse": "a"}, "choix : une question « texte » n'a pas de choix"),
        ({"type": "texte", "choix_1": "", "choix_2": "", "reponse": "a||b"}, "reponse"),
    ],
)
def test_invalid_rows_name_the_column(changes: dict[str, str], message: str) -> None:
    parsed, errors = parse_question(make_row(**changes))
    assert parsed is None
    assert len(errors) == 1
    assert message in str(errors[0])
    assert errors[0].fix


def test_valid_row_uses_defaults() -> None:
    parsed, errors = parse_question(make_row(type="QCM", niveau="a1"))
    assert errors == []
    assert parsed
    assert (parsed.level, parsed.draft.time_limit, parsed.modified) == ("A1", 20, False)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"ID3\x04", "mp3"),
        (b"\xff\xfb\x90\x00", "mp3"),
        (b"OggS\x00", "ogg"),
        (b"\0\0\0\x20ftypM4A ", "m4a"),
        (b"\xff\xd8\xff\xe0", None),
        (b"<html>", None),
        (b"", None),
    ],
)
def test_audio_detection(data: bytes, expected: str | None) -> None:
    assert detect_audio(data) == expected


def test_french_signs_stay_with_their_word() -> None:
    sentence = clean_sentence("Il dit :  « Tu viens ? » Oui !")
    assert sentence == "Il dit\u00a0: «\u00a0Tu viens\u00a0?\u00a0» Oui\u00a0!"
    assert clean_sentence(sentence) == sentence
    plain, spaced = make_draft(statement="Ça va ?"), make_draft(statement="Ça va\u00a0?")
    assert plain.fingerprint == spaced.fingerprint
