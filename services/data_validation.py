"""Lossless mapping, explicit interpretation, and row-level quality flags."""
from dataclasses import dataclass
import hashlib
import json
import re
import pandas as pd
from services.standard_schema import FIELDS, MEANINGFUL

YES_NO = {'yes': True, 'true': True, '1': True, 'no': False, 'false': False, '0': False}
US_STATES = set('AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC'.split())


@dataclass
class ValidationResult:
    frame: pd.DataFrame
    fields: pd.DataFrame
    findings: pd.DataFrame
    review: pd.Series
    errors: list
    mapping: dict
    options: dict
    dataset_id: str

    @property
    def valid(self):
        return not self.errors


def present(series):
    return series.notna() & series.astype('string').str.strip().ne('').fillna(False)


def validate_data(raw, mapping, source_id, options=None):
    options = dict(options or {})
    mapping = {col: field for col, field in mapping.items() if field in FIELDS}
    errors, findings, field_rows = [], [], []
    review = pd.Series(False, index=raw.index)
    def finding(level, name, mask=None, detail=''):
        nonlocal review
        count = int(mask.sum()) if mask is not None else 0
        findings.append({'Status': level, 'Check': name, 'Records': count, 'Explanation': detail})
        if mask is not None and level != 'Passed':
            review |= mask
        if level == 'Error':
            errors.append(name)
    if len(set(mapping.values())) != len(mapping):
        finding('Error', 'Multiple columns map to the same field', detail='Choose one source column per standard field.')
    if set(mapping) - set(raw.columns):
        finding('Error', 'A mapped column is missing from the upload')
    standard = pd.DataFrame(index=raw.index)
    for column, field in mapping.items():
        if column not in raw:
            continue
        original = raw[column].astype('string')
        standard[field] = original.where(present(original), pd.NA)
        if field != 'customer_feedback':
            standard[field] = standard[field].str.strip()
        missing = ~present(original)
        formatted = present(original) & original.ne(original.str.strip())
        if formatted.any():
            finding('Warning', f'{field}: surrounding whitespace', formatted, 'Original values are preserved; standardized categorical values are trimmed.')
        if missing.any():
            finding('Warning', f'{field}: missing or empty values', missing, 'Rows are retained; no replacement value is invented.')
        if field not in {'customer_feedback', 'record_id', 'date', 'rating', 'response'}:
            labels = original.loc[present(original)].str.strip()
            variants = labels.groupby(labels.str.casefold()).nunique()
            inconsistent = labels.str.casefold().isin(variants[variants.gt(1)].index).reindex(raw.index, fill_value=False)
            if inconsistent.any():
                finding('Warning', f'{field}: inconsistent capitalization', inconsistent, 'Review label variants. They have not been merged.')
            unusual = original.str.contains(r'[\r\n\t]', regex=True, na=False)
            if unusual.any():
                finding('Warning', f'{field}: unexpected label formatting', unusual, 'Control characters in categorical values need review.')
            expected = options.get('expected_values', {}).get(field)
            if expected:
                unexpected = present(standard[field]) & ~standard[field].isin(expected)
                finding('Warning' if unexpected.any() else 'Passed', f'{field}: labels outside the supplied list', unexpected, 'Values are compared with your optional expected labels, preserved, and flagged for review.')
        field_rows.append({'Standard field': field, 'Original column': column, 'Detected type': str(raw[column].dtype),
                           'Missing values': int(missing.sum()), 'Missing %': round(100 * missing.mean(), 2), 'Status': 'Warning' if missing.any() or formatted.any() else 'Passed'})
    if not any(field in standard and present(standard[field]).any() for field in MEANINGFUL):
        finding('Error', 'No meaningful analytical values', detail='Map a non-empty feedback, category, subcategory, intent, or numeric rating column.')
    dup = raw.duplicated(keep=False)
    finding('Warning' if dup.any() else 'Passed', 'Duplicate records', dup, 'All copies are retained.')
    standard['is_duplicate_record'] = dup
    if 'record_id' in standard:
        ids = standard.record_id
        dup_ids = present(ids) & ids.duplicated(keep=False)
        finding('Warning' if dup_ids.any() else 'Passed', 'Duplicate source identifiers', dup_ids, 'A unique internal identifier is provided separately.')
    if 'date' in standard:
        values = standard.date
        ambiguous = values.str.match(r'^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}(?:\s.*)?$', na=False)
        parts = values.str.extract(r'^(\d{1,2})[/.-](\d{1,2})[/.-]')
        ambiguous = (ambiguous.astype('boolean') & pd.to_numeric(parts[0], errors='coerce').between(1,12).astype('boolean') & pd.to_numeric(parts[1], errors='coerce').between(1,12).astype('boolean') & parts[0].ne(parts[1]).astype('boolean')).fillna(False)
        preference = options.get('dayfirst')
        fmt = options.get('date_format', '').strip()
        if ambiguous.any() and preference is None and not fmt:
            finding('Error', 'Choose how to read ambiguous dates', ambiguous, 'Select day-first, month-first, or an explicit date format. No interpretation is silently activated.')
        parsed = pd.to_datetime(values, format=fmt or 'mixed', dayfirst=bool(preference), utc=True, errors='coerce')
        invalid = present(values) & parsed.isna()
        finding('Warning' if invalid.any() else 'Passed', 'Invalid dates', invalid, 'Invalid dates remain in original data and are excluded only from date-based charts.')
        standard['date'] = parsed
    if 'rating' in standard:
        values = standard.rating
        numeric = pd.to_numeric(values, errors='coerce')
        invalid = present(values) & (numeric.isna() | numeric.isin([float('inf'), -float('inf')]))
        numeric = numeric.mask(invalid)
        finding('Warning' if invalid.any() else 'Passed', 'Invalid numeric ratings', invalid, 'Invalid values are retained in original data and excluded from numeric calculations.')
        if numeric.notna().any() and not options.get('rating_confirmed'):
            finding('Error', 'Confirm the rating scale', detail='Review supplied scores and confirm their scale; no 1–5 range is assumed.')
        bounds = options.get('rating_bounds')
        if bounds:
            low, high = bounds
            if low >= high:
                finding('Error', 'Rating minimum must be below maximum')
            outside = numeric.notna() & ~numeric.between(low, high)
            finding('Warning' if outside.any() else 'Passed', 'Ratings outside confirmed scale', outside, 'Out-of-range values are flagged and excluded from numeric calculations, not deleted.')
            numeric = numeric.mask(outside)
        standard['rating'] = numeric
        other_meaningful = any(field in standard and present(standard[field]).any() for field in MEANINGFUL - {'rating'})
        if not numeric.notna().any() and not other_meaningful:
            finding('Error', 'No usable analytical values', detail='All supplied ratings are invalid and no other analytical field is mapped.')
    if 'timely_response' in standard:
        source = standard.timely_response.str.casefold()
        unknown = present(source) & ~source.isin(YES_NO)
        finding('Warning' if unknown.any() else 'Passed', 'Unsupported timely response values', unknown, 'Supported values are yes/no, true/false, or 1/0. Unknown values are not counted as late.')
        standard['timely_response'] = source.map(YES_NO).astype('boolean')
        options['timely_validated'] = not unknown.any()
    if 'location' in standard and options.get('location_kind') == 'US state codes':
        source = standard.location.str.upper()
        invalid = present(source) & ~source.isin(US_STATES)
        finding('Warning' if invalid.any() else 'Passed', 'Unrecognized US state codes', invalid, 'Only recognized state codes can be mapped; all locations remain in tables.')
        standard['location_code'] = source.where(source.isin(US_STATES))
    identity = source_id + json.dumps(mapping, sort_keys=True) + json.dumps(options, sort_keys=True)
    dataset_id = 'upload_' + hashlib.sha256(identity.encode()).hexdigest()[:20]
    occurrences = {}
    identifiers = []
    for row in raw.itertuples(index=False, name=None):
        signature = hashlib.sha256(json.dumps([str(value) for value in row], ensure_ascii=False).encode()).hexdigest()[:24]
        occurrences[signature] = occurrences.get(signature, 0) + 1
        identifiers.append(f'{dataset_id}:{signature}:{occurrences[signature]}')
    standard['internal_id'] = identifiers
    standard['requires_review'] = review
    for row in field_rows:
        field = row['Standard field']
        if field in {'date', 'rating'}:
            row['Detected type'] = str(standard[field].dtype)
        related = [item['Status'] for item in findings if item['Check'].startswith(field + ':') or (field == 'date' and 'date' in item['Check']) or (field == 'rating' and 'rating' in item['Check'].lower())]
        if 'Error' in related:
            row['Status'] = 'Error'
        elif 'Warning' in related:
            row['Status'] = 'Warning'
    return ValidationResult(standard, pd.DataFrame(field_rows), pd.DataFrame(findings), review, errors, mapping, options, dataset_id)
