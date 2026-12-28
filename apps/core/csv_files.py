"""Write CSV files that Excel and LibreOffice open correctly in French."""

import csv
import io
from collections.abc import Iterable, Mapping

from django.http import HttpResponse


def write_rows(columns: Iterable[str], rows: Iterable[Mapping[str, str]]) -> str:
    output = io.StringIO(newline="")
    # Excel needs this mark to recognise UTF-8.
    output.write("\ufeff")
    writer = csv.DictWriter(output, list(columns), delimiter=";", restval="")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def csv_response(content: str, file_name: str) -> HttpResponse:
    response = HttpResponse(content, content_type="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{file_name}"'
    return response
