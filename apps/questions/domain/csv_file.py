"""Read the CSV files of the question import."""

import csv
import io
from collections.abc import Mapping
from dataclasses import dataclass, field

from apps.questions.domain.problems import RowProblem

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000

COLUMNS = (
    "id_externe",
    "type",
    "niveau",
    "theme",
    "enonce",
    "choix_1",
    "choix_2",
    "choix_3",
    "choix_4",
    "reponse",
    "accents_stricts",
    "explication",
    "duree",
    "image",
    "audio",
    "source",
    "url_source",
    "licence",
    "attribution",
    "modifiee",
)
REQUIRED_COLUMNS = (
    "type",
    "niveau",
    "theme",
    "enonce",
    "reponse",
    "source",
    "licence",
    "attribution",
)
# Added to the file of rejected rows. Accepted on import, so a corrected file can be sent back.
REPORT_COLUMNS = ("ligne", "motif")


class CsvFileError(Exception):
    """The whole file is unusable. The message is in French."""


@dataclass(frozen=True)
class CsvRow:
    # Position in the file as a spreadsheet shows it: the header is row 1.
    number: int
    values: Mapping[str, str]
    errors: tuple[RowProblem, ...] = field(default=())


def decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise CsvFileError("Le fichier dépasse 5 Mo. Coupez-le en plusieurs fichiers.")
    if data.startswith(b"PK"):
        raise CsvFileError(
            "C'est un fichier de tableur (Excel ou LibreOffice), pas un fichier CSV. Ouvrez-le, "
            "choisissez « Enregistrer sous », puis le format « CSV UTF-8 »."
        )
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CsvFileError(
            "Le fichier n'est pas en UTF-8, donc les accents seraient faux. Dans votre tableur, "
            "choisissez « Enregistrer sous », puis le format « CSV UTF-8 »."
        ) from None
    if "\0" in content:
        raise CsvFileError(
            "Ce fichier n'est pas un fichier CSV. Dans votre tableur, choisissez "
            "« Enregistrer sous », puis le format « CSV UTF-8 »."
        )
    return content


def read_rows(content: str) -> list[CsvRow]:
    first_line = content.partition("\n")[0]
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    reader = csv.reader(io.StringIO(content, newline=""), delimiter=delimiter, strict=True)
    try:
        header = [name.strip().lower() for name in next(reader, [])]
        _check_header(header)
        rows = [
            _build_row(number, header, cells)
            for number, cells in enumerate(reader, start=2)
            if any(cell.strip() for cell in cells)
        ]
    except csv.Error:
        raise CsvFileError(
            f"Le fichier est mal formé vers la ligne {reader.line_num}. Un guillemet « \" » n'est "
            "sans doute pas fermé : ajoutez-le ou effacez-le."
        ) from None
    if not rows:
        raise CsvFileError(
            "Le fichier ne contient aucune question. Écrivez une question par ligne, "
            "sous la ligne des titres."
        )
    if len(rows) > MAX_ROWS:
        raise CsvFileError(f"Le fichier dépasse {MAX_ROWS} lignes. Coupez-le en deux.")
    return rows


def _check_header(header: list[str]) -> None:
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        raise CsvFileError(
            f"Colonnes manquantes : {', '.join(missing)}. La première ligne doit garder les titres "
            "du modèle. Téléchargez-le à nouveau et recopiez vos questions."
        )
    unknown = [name for name in header if name not in (*COLUMNS, *REPORT_COLUMNS)]
    if unknown:
        names = ", ".join(name[:30] or "(sans nom)" for name in unknown[:5])
        raise CsvFileError(
            f"Colonnes inconnues : {names}. Effacez-les, ou corrigez leur titre d'après le modèle."
        )
    if len(set(header)) < len(header):
        raise CsvFileError("Une colonne apparaît deux fois. Effacez celle qui est en trop.")


def _build_row(number: int, header: list[str], cells: list[str]) -> CsvRow:
    values = dict(zip(header, cells, strict=False))
    if len(cells) == len(header):
        return CsvRow(number, values)
    return CsvRow(
        number,
        values,
        (
            RowProblem(
                "",
                f"Cette ligne a {len(cells)} cellules au lieu de {len(header)}.",
                "Un point-virgule dans un texte coupe la ligne en trop de cellules. "
                "Remplissez le fichier dans un tableur, ou mettez le texte entre guillemets.",
            ),
        ),
    )
