"""Dataset-isolated, session-only product discovery and PM prioritization.

Evidence counts describe source rows. Scores and problem/solution claims are PM
inputs, never inferred from frequency. No network calls or persistence.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
import uuid
import pandas as pd
from services.data_validation import present
from services.safe_export import csv_download

STATUSES = ('Discovered', 'Under Review', 'Validate Further', 'Approved for PRD', 'Deferred')
TEXT_FIELDS = ('title','customer_problem','target_segment','category','potential_root_cause','proposed_solution',
               'alternative_solution','customer_benefit','business_impact','success_metric','assumptions','risks','owner')
MAX_IMPORT_BYTES = 20 * 1024 * 1024


def opportunity_store(state, dataset_id):
    if 'productiq_opportunities' not in state:
        state['productiq_opportunities'] = {}
    return state['productiq_opportunities'].setdefault(dataset_id, {'schema_version':1, 'items':{}, 'high_priority_threshold':9.0})


def priority_score(impact, confidence, effort):
    values = (impact,confidence,effort)
    if all(value is None for value in values):
        return None
    if any(type(value) is not int or not 1 <= value <= 5 for value in values):
        raise ValueError('Impact, confidence, and effort must each be whole numbers from 1 to 5, or all remain unscored.')
    return impact * confidence / effort


def clean(value):
    if value is None or value is pd.NA:
        return ''
    if pd.isna(value):
        return ''
    return str(value)


def record_example(dataset, record_id):
    rows = dataset.frame.loc[dataset.frame.internal_id.eq(record_id)]
    if rows.empty:
        raise ValueError('A supporting record does not belong to the active dataset.')
    row = rows.iloc[0]
    return _example_from_row(row)


def _example_from_row(row):
    result = {'record_id':row['internal_id']}
    for field in ('customer_feedback','category','subcategory','intent','company','product','date','rating'):
        if field in row:
            result[field] = clean(row[field])
    return result


def record_evidence(dataset, record_id, note=''):
    example = record_example(dataset, record_id)
    return {'evidence_id':'record:'+record_id, 'kind':'record','dataset_id':dataset.dataset_id,
            'source_dataset':dataset.name, 'field':'record', 'label':example.get('intent') or example.get('category') or 'Saved record',
            'record_ids':[record_id], 'record_count':1, 'denominator':len(dataset.frame),
            'share':100/len(dataset.frame) if len(dataset.frame) else None, 'examples':[example], 'research_note':clean(note)}


def evidence_catalog(dataset, saved):
    """Actual source group membership, plus linked saved examples. No invented text."""
    result = []
    frame = dataset.frame
    for field in ('category','subcategory','intent'):
        if field not in frame:
            continue
        for label, group in frame.loc[present(frame[field])].groupby(field,sort=True):
            value = clean(label)
            digest = hashlib.sha256((field+'\0'+value).encode()).hexdigest()[:16]
            examples = group
            if 'customer_feedback' in group:
                examples = group.loc[present(group.customer_feedback)].drop_duplicates('customer_feedback')
            ids = sorted(set(group.internal_id))
            result.append({'evidence_id':'group:'+digest,'kind':'group','dataset_id':dataset.dataset_id,
                           'source_dataset':dataset.name,'field':field,'label':value,'record_ids':ids,'record_count':len(ids),
                           'denominator':len(frame), 'share':100*len(ids)/len(frame) if len(frame) else None,
                           'examples':[_example_from_row(row) for _,row in examples.head(5).iterrows()],'research_note':''})
    valid_ids = set(frame.internal_id)
    original_ids = dict(zip(frame.record_id.astype('string'),frame.internal_id)) if 'record_id' in frame else {}
    for saved_item in saved.get('items',{}).values():
        query_id = saved_item['query_id']
        record_id = query_id if query_id in valid_ids else original_ids.get(query_id)
        if record_id is not None:
            item = record_evidence(dataset,record_id,saved_item.get('research_note',''))
            if not any(old['evidence_id']==item['evidence_id'] for old in result):
                result.append(item)
    return result


def evidence_count(items):
    return len({record_id for item in items for record_id in item['record_ids']})


def evidence_fingerprint(items):
    return hashlib.sha256(json.dumps(items,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def validate_evidence(dataset, items):
    if not isinstance(items,list) or len(items)>500:
        raise ValueError('Supporting evidence must be a list with no more than 500 entries.')
    unique = {}
    known_ids = set(dataset.frame.internal_id)
    for item in items:
        if not isinstance(item,dict) or item.get('dataset_id') != dataset.dataset_id:
            raise ValueError('Evidence from different datasets cannot be combined.')
        ids = item.get('record_ids')
        if not isinstance(ids,list) or not ids or any(not isinstance(value,str) for value in ids) or len(ids)!=len(set(ids)) or not set(ids)<=known_ids:
            raise ValueError('Evidence contains invalid, duplicate, or unavailable record IDs.')
        if item.get('kind')=='record':
            if len(ids)!=1:
                raise ValueError('A saved example must identify exactly one record.')
            canonical = record_evidence(dataset,ids[0],item.get('research_note',''))
        elif item.get('kind')=='group':
            field,label = item.get('field'),item.get('label')
            if field not in ('category','subcategory','intent') or field not in dataset.frame or not isinstance(label,str):
                raise ValueError('The evidence grouping field is not available in this dataset.')
            group = dataset.frame.loc[dataset.frame[field].eq(label)]
            if set(group.internal_id)!=set(ids):
                raise ValueError('Group evidence no longer matches the source records. Review and reselect the group.')
            digest = hashlib.sha256((field+'\0'+label).encode()).hexdigest()[:16]
            canonical = {'evidence_id':'group:'+digest,'kind':'group','dataset_id':dataset.dataset_id,
                         'source_dataset':dataset.name,'field':field,'label':label,'record_ids':sorted(ids),
                         'record_count':len(ids),'denominator':len(dataset.frame),'share':100*len(ids)/len(dataset.frame)}
            examples = item.get('examples',[])
            if not isinstance(examples,list) or len(examples)>5 or any(not isinstance(example,dict) or not isinstance(example.get('record_id'),str) for example in examples):
                raise ValueError('Group snapshots support up to five original examples.')
            canonical['examples'] = [record_example(dataset, example.get('record_id')) for example in examples]
            if any(example['record_id'] not in ids for example in canonical['examples']):
                raise ValueError('An example does not belong to its supporting group.')
            canonical['research_note'] = clean(item.get('research_note',''))
        else:
            raise ValueError('Unrecognized evidence type.')
        # Imported text must agree with the current original data, not just an ID.
        if item.get('examples') != canonical['examples'] or item.get('record_count') != canonical['record_count']:
            raise ValueError('Evidence text or counts differ from the active source. Review the original data.')
        unique[canonical['evidence_id']] = canonical
    return list(unique.values())


def save_opportunity(store, dataset, values, evidence=None, opportunity_id=None, reviewed=False):
    if opportunity_id is not None and opportunity_id not in store['items']:
        raise ValueError('This opportunity is no longer available.')
    text = {}
    for field in TEXT_FIELDS:
        value = values.get(field,'')
        if not isinstance(value,str) or len(value)>20000:
            raise ValueError('Opportunity fields must be text of at most 20,000 characters.')
        text[field] = value.strip()
    if not text['title'] or not text['customer_problem']:
        raise ValueError('Add an opportunity title and customer problem.')
    status = values.get('status','Discovered')
    if status not in STATUSES:
        raise ValueError('Choose a supported opportunity status.')
    scores = {field:values.get(field) for field in ('impact','confidence','effort')}
    score = priority_score(**scores)
    evidence = validate_evidence(dataset,evidence or [])
    if status=='Approved for PRD' and (not reviewed or evidence_count(evidence)==0):
        raise ValueError('Review the supporting evidence and confirm it before approving for PRD. At least one linked source record is required.')
    previous = store['items'].get(opportunity_id,{})
    now = datetime.now(timezone.utc).isoformat()
    identifier = opportunity_id or 'OPP-'+uuid.uuid4().hex[:12].upper()
    record = dict(text, **scores, opportunity_id=identifier, dataset_id=dataset.dataset_id,
                  dataset_name=dataset.name, source_dataset=dataset.source, status=status, priority_score=score,
                  evidence=deepcopy(evidence), evidence_count=evidence_count(evidence),
                  evidence_reviewed=bool(reviewed), reviewed_evidence_fingerprint=evidence_fingerprint(evidence) if reviewed else '',
                  created_at=previous.get('created_at',now), updated_at=now, revision=previous.get('revision',0)+1)
    store['items'][identifier] = record
    return record


def delete_opportunity(store, opportunity_id, confirmed=False):
    if not confirmed:
        return False
    return store['items'].pop(opportunity_id,None) is not None


def backlog_table(store, search='', statuses=(), categories=(), sort_by='priority_score', descending=True):
    columns = ['opportunity_id','title','category','evidence_count','impact','confidence','effort','priority_score','status','owner']
    table = pd.DataFrame([{field:item.get(field) for field in columns} for item in store['items'].values()],columns=columns)
    query = search.strip()
    if query:
        mask = pd.Series(False,index=table.index)
        for field in ('opportunity_id','title','category','owner'):
            mask |= table[field].astype('string').str.contains(query,case=False,regex=False,na=False)
        table = table.loc[mask]
    if statuses:
        table = table.loc[table.status.isin(statuses)]
    if categories:
        table = table.loc[table.category.isin(categories)]
    if sort_by not in columns:
        raise ValueError('Unknown backlog sort field.')
    return table.sort_values([sort_by,'opportunity_id'] if sort_by!='opportunity_id' else [sort_by],ascending=[not descending,True] if sort_by!='opportunity_id' else [not descending],na_position='last',kind='stable').reset_index(drop=True)


def summary(store):
    items = list(store['items'].values())
    return {'total':len(items), 'review':sum(item['status']=='Under Review' for item in items),
            'high':sum(item['priority_score'] is not None and item['priority_score']>=store['high_priority_threshold'] for item in items),
            'approved':sum(item['status']=='Approved for PRD' for item in items)}


def export_json(store,dataset):
    return json.dumps({'format':'productiq_opportunities','schema_version':1,
                       'dataset':{'dataset_id':dataset.dataset_id,'name':dataset.name,'source':dataset.source,
                                  'mapping':dataset.mapping,'interpretation_options':dataset.options},
                       'high_priority_threshold':store['high_priority_threshold'],
                       'opportunities':list(store['items'].values())},ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')


def export_csv(store):
    table = pd.DataFrame(list(store['items'].values()))
    if table.empty:
        return csv_download(backlog_table(store))
    table['evidence'] = table.evidence.map(lambda value:json.dumps(value,ensure_ascii=False))
    return csv_download(table)


def import_json(store,dataset,data,replace_existing=False):
    """Validate everything before an atomic merge; imports cannot claim new evidence."""
    if len(data)>MAX_IMPORT_BYTES:
        raise ValueError('Opportunity imports must be 20 MB or smaller.')
    try:
        document = json.loads(data.decode('utf-8-sig'),parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Non-finite numbers are not supported.')))
    except (UnicodeError,ValueError,RecursionError):
        raise ValueError('Choose a valid ProductIQ opportunity JSON export.') from None
    if not isinstance(document,dict) or document.get('format')!='productiq_opportunities' or document.get('schema_version')!=1:
        raise ValueError('This is not a supported ProductIQ opportunity export.')
    metadata = document.get('dataset')
    if not isinstance(metadata,dict) or metadata.get('dataset_id')!=dataset.dataset_id:
        raise ValueError('This export belongs to a different dataset. Select the original source before importing.')
    records = document.get('opportunities')
    if not isinstance(records,list) or len(records)>1000:
        raise ValueError('An import can contain up to 1,000 opportunities.')
    threshold = document.get('high_priority_threshold',9.0)
    if type(threshold) not in (int,float) or not math.isfinite(threshold) or not 1<=threshold<=25:
        raise ValueError('The high-priority threshold must be between 1 and 25.')
    staged = {'items':{}}
    for record in records:
        if not isinstance(record,dict):
            raise ValueError('An opportunity record is malformed.')
        identifier = record.get('opportunity_id')
        if not isinstance(identifier,str) or not identifier.startswith('OPP-') or len(identifier)>80 or identifier in staged['items']:
            raise ValueError('Opportunity identifiers are invalid or repeated.')
        if record.get('dataset_id')!=dataset.dataset_id:
            raise ValueError('An opportunity belongs to a different dataset.')
        checked = save_opportunity(staged,dataset,record,record.get('evidence',[]),reviewed=record.get('evidence_reviewed') is True)
        staged['items'].pop(checked['opportunity_id'])
        checked['opportunity_id'] = identifier
        checked['created_at'] = clean(record.get('created_at')) or checked['created_at']
        checked['imported_at'] = datetime.now(timezone.utc).isoformat()
        staged['items'][identifier] = checked
    conflicts = set(store['items']) & set(staged['items'])
    if conflicts and not replace_existing:
        raise ValueError('Matching opportunity IDs already exist. Confirm replacement of those opportunities to continue.')
    store['items'].update(staged['items'])
    store['high_priority_threshold'] = float(threshold)
    return len(staged['items'])


def create_prd_handoff(state, store, opportunity_id):
    item = store['items'].get(opportunity_id)
    if not item or item['status']!='Approved for PRD' or not item['evidence_reviewed'] or not item['evidence_count']:
        raise ValueError('Select an approved opportunity with reviewed supporting evidence.')
    if item.get('reviewed_evidence_fingerprint')!=evidence_fingerprint(item['evidence']):
        raise ValueError('Supporting evidence changed. Review and approve the opportunity again.')
    if 'productiq_prd_handoffs' not in state:
        state['productiq_prd_handoffs'] = {}
    payload = {'schema_version':1,'opportunity':deepcopy(item),'evidence':deepcopy(item['evidence']),
               'dataset_id':item['dataset_id'],'opportunity_id':item['opportunity_id'],'source_revision':item['revision'],
               'prepared_at':datetime.now(timezone.utc).isoformat()}
    state['productiq_prd_handoffs'][item['dataset_id']] = payload
    return payload
