"""Capabilities depend on usable values and confirmed semantics, not just headers."""
from services.data_validation import present


def detect_capabilities(frame, options=None):
    options = options or {}
    has = lambda field: field in frame and bool(present(frame[field]).any())
    feedback, intent, date = has('customer_feedback'), has('intent'), has('date')
    companies = int(frame.company.nunique()) if has('company') else 0
    reasons = {
        'feedback': (feedback, 'Add a customer feedback column to explore individual customer messages.'),
        'category': (has('category'), 'Category breakdown is unavailable because no usable category column is mapped.'),
        'subcategory': (has('subcategory'), 'Subcategory breakdown requires a supplied subcategory column.'),
        'intent': (intent, 'Intent analysis requires a supplied intent column; labels are not generated.'),
        'date': (date, 'Monthly trends are unavailable because this dataset has no usable date column.'),
        'company': (companies > 0, 'Company filtering requires a company column.'),
        'company_comparison': (companies >= 2, 'Company comparison requires at least two companies.'),
        'rating': (has('rating') and options.get('rating_confirmed', False), 'Rating analysis requires numeric ratings and a confirmed scale.'),
        'response': (has('response_status') and options.get('status_confirmed', False), 'Response breakdown requires a supplied status column and confirmation of its meaning.'),
        'location': (has('location'), 'Geographic distribution requires a location column.'),
        'map': (has('location_code'), 'Maps require confirmed, recognized US state codes. Other locations can be shown in a table.'),
        'sentiment': (has('sentiment'), 'Sentiment distribution requires supplied sentiment labels; none are generated.'),
        'timely': (has('timely_response') and options.get('timely_validated', False), 'Timely response metrics require validated yes/no values.'),
    }
    return {key: {'available': bool(value), 'reason': '' if value else reason} for key, (value, reason) in reasons.items()}
