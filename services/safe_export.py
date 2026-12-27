"""Protect spreadsheet CSV downloads without changing stored source values."""
import pandas as pd


def safe_cell(value):
    if isinstance(value, str) and value.lstrip(' \t\r\n\ufeff\v\f').startswith(('=', '+', '-', '@')):
        return "'" + value
    if isinstance(value, str) and value.startswith(('\t', '\r', '\n')):
        return "'" + value
    return value


def csv_download(frame):
    safe = frame.copy()
    for column in safe.columns:
        safe[column] = safe[column].map(safe_cell)
    return safe.to_csv(index=False, lineterminator='\n').encode('utf-8-sig')
