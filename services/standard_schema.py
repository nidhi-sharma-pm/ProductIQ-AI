"""Configurable standard fields and conservative, local-only header suggestions."""
from difflib import SequenceMatcher
import re

FIELDS = {
    'record_id': 'An existing identifier; duplicate or missing IDs receive a separate internal ID.',
    'customer_feedback': 'The original customer message, review, or request.',
    'date': 'When the record was created or received.',
    'company': 'The company or brand associated with the record.',
    'product': 'The product or service mentioned.',
    'category': 'A supplied topic or issue group.',
    'subcategory': 'A supplied more detailed topic; this is not an intent.',
    'intent': 'A supplied label for what the customer wants to do.',
    'rating': 'A numeric score on a scale you confirm.',
    'response': 'A supplied company or agent reply.',
    'response_status': 'A supplied workflow status whose meaning you confirm.',
    'timely_response': 'A supplied yes/no response-timeliness flag.',
    'location': 'A supplied location; do not assume cities are state codes.',
    'channel': 'Where the record came from.',
    'sentiment': 'An existing supplied sentiment label; none is generated.',
    'priority': 'An existing supplied priority label.',
}
ALIASES = {
    'customer_feedback': 'feedback review review_text customer_review comment comments message complaint complaint_text description customer_query text instruction narrative consumer_complaint_narrative',
    'date': 'date created_at timestamp submission_date review_date date_received complaint_date',
    'company': 'company brand organization business company_name',
    'product': 'product product_name service app_name',
    'category': 'category issue topic complaint_type request_category',
    'subcategory': 'subcategory sub_category sub_issue',
    'intent': 'intent intent_label request_intent query_intent',
    'rating': 'rating stars review_score customer_rating',
    'response': 'response company_response reply agent_response company_response_to_consumer',
    'response_status': 'status ticket_status resolution_status response_status complaint_status',
    'location': 'state city location region',
    'channel': 'channel source submitted_via',
    'record_id': 'id record_id ticket_id complaint_id review_id query_id',
    'timely_response': 'timely_response timely_response_standardized timely_response_is_timely',
    'sentiment': 'sentiment supplied_sentiment sentiment_label',
    'priority': 'priority ticket_priority',
}
ALIASES = {field: set(values.split()) | {field} for field, values in ALIASES.items()}
MEANINGFUL = {'customer_feedback', 'category', 'subcategory', 'intent', 'rating'}


def normalize_header(value):
    return re.sub(r'[^a-z0-9]+', '_', str(value).strip().casefold()).strip('_')


def suggest_mapping(frame):
    suggestions = {}
    for column in frame.columns:
        name = normalize_header(column)
        exact = [field for field, aliases in ALIASES.items() if name in aliases]
        sample = frame[column].dropna().astype(str).str.strip()
        if len(exact) == 1:
            field = exact[0]
            status = 'Auto-matched'
            # Header matches alone cannot establish the semantics of a score/date.
            if field in {'date', 'rating', 'timely_response', 'response_status', 'location'}:
                status = 'Suggested — Review Required'
        else:
            field, status = None, 'Unmapped'
            if name not in {'label', 'score', 'type'} and len(name) >= 6:
                scores = sorted(((max(SequenceMatcher(None, name, alias).ratio() for alias in aliases), key)
                                 for key, aliases in ALIASES.items()), reverse=True)
                if scores[0][0] >= .9 and scores[0][0] - scores[1][0] >= .08:
                    field, status = scores[0][1], 'Suggested — Review Required'
        reason = 'Exact header alias' if exact else 'Conservative spelling suggestion' if field else 'Choose a meaning or leave unmapped'
        if field == 'rating' and len(sample):
            import pandas as pd
            if pd.to_numeric(sample, errors='coerce').isna().any():
                reason += '; some values are not numeric'
                status = 'Suggested — Review Required'
        suggestions[column] = {'field': field, 'status': status, 'reason': reason}
    # A collision always needs human resolution.
    for item in suggestions.values():
        if item['field'] and sum(other['field'] == item['field'] for other in suggestions.values()) > 1:
            item['status'] = 'Suggested — Review Required'
            item['reason'] += '; another column has the same suggestion'
    return suggestions
