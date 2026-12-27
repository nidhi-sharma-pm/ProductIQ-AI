"""Strict in-memory CSV ingestion. Values remain strings, including literal NA."""
import csv
from dataclasses import dataclass
from io import StringIO
import pandas as pd

DEFAULT_LIMIT_MB = 20
ENCODINGS = {'Auto': None, 'UTF-8': 'utf-8-sig', 'Windows-1252': 'cp1252', 'Latin-1': 'latin-1'}
DELIMITERS = {'Auto': None, 'Comma': ',', 'Semicolon': ';', 'Tab': '\t'}


class ImportProblem(ValueError):
    pass


@dataclass
class ParsedCSV:
    frame: pd.DataFrame
    encoding: str
    delimiter: str
    size: int


def read_csv_upload(data, filename, limit_mb=DEFAULT_LIMIT_MB, encoding='Auto', delimiter='Auto'):
    if not str(filename).lower().endswith('.csv'):
        raise ImportProblem('Choose a file ending in .csv.')
    if len(data) > limit_mb * 1024 * 1024:
        raise ImportProblem(f'This file exceeds the {limit_mb:g} MB limit. Choose a smaller file or change the limit.')
    if not data or not data.strip():
        raise ImportProblem('This file is empty. Include a header row and at least one record.')
    codec = ENCODINGS.get(encoding)
    try:
        text = data.decode(codec or 'utf-8-sig')
    except (UnicodeError, LookupError):
        raise ImportProblem('The encoding could not be read. Try Windows-1252 or Latin-1 in import options.') from None
    if '\x00' in text:
        raise ImportProblem('This does not look like a text CSV. Export it as UTF-8 CSV and try again.')
    sep = DELIMITERS.get(delimiter)
    if sep is None:
        try:
            sep = csv.Sniffer().sniff(text[:65536], delimiters=',;\t').delimiter
        except csv.Error:
            sep = ','  # Single-column CSVs are valid.
    try:
        rows = list(csv.reader(StringIO(text, newline=''), delimiter=sep, strict=True))
    except csv.Error:
        raise ImportProblem('CSV formatting is invalid. Check quotation marks and the selected separator.') from None
    rows = [row for row in rows if row]  # Blank physical lines are not records.
    if not rows:
        raise ImportProblem('No readable column headers were found.')
    header = rows[0]
    if any(not value.strip() for value in header):
        raise ImportProblem('Every column needs a non-empty header in the first row.')
    normalized = [value.strip().casefold() for value in header]
    if len(set(normalized)) != len(header):
        raise ImportProblem('Duplicate column names were found. Give each column a different name.')
    if all(_numeric(value) for value in header) or all(value.lower().startswith('unnamed:') for value in header):
        raise ImportProblem('The first row looks like data rather than column headers. Add meaningful headers.')
    if len(rows) < 2:
        raise ImportProblem('The file contains headers but no records.')
    if any(len(row) != len(header) for row in rows[1:]):
        raise ImportProblem('Rows have different numbers of values. Check the separator and quote messages containing commas or line breaks.')
    frame = pd.DataFrame(rows[1:], columns=header, dtype='string')
    detected = encoding if codec else ('UTF-8 with BOM' if data.startswith(b'\xef\xbb\xbf') else 'UTF-8')
    return ParsedCSV(frame, detected, sep, len(data))


def _numeric(value):
    try:
        float(value)
        return True
    except ValueError:
        return False
