"""Manual templates, citation/completeness checks, immutable versions, and exports."""
from copy import deepcopy
from datetime import datetime,timezone
from io import BytesIO
import json
import re
import uuid
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from pydantic import ValidationError
from services.prd_models import PRD,PRDInputs,Statement,SECTION_TITLES,Challenge,PERSPECTIVES


class DocumentProblem(ValueError):
    pass


def prd_store(state,dataset_id):
    if 'productiq_prds' not in state:
        state['productiq_prds']={}
    return state['productiq_prds'].setdefault(dataset_id,{'documents':{},'active_id':None})


def validate_context(inputs, dataset_id, source_ids):
    inputs=PRDInputs.model_validate(inputs)
    if inputs.dataset_id!=dataset_id:
        raise DocumentProblem('These inputs belong to a different dataset.')
    if not inputs.feature_name.strip() or not inputs.problem_statement.strip():
        raise DocumentProblem('Enter a feature name and customer problem before creating a PRD.')
    ids=[item.record_id for item in inputs.customer_evidence]
    if len(ids)>15 or len(ids)!=len(set(ids)) or not set(ids)<=set(source_ids):
        raise DocumentProblem('Select up to 15 distinct source records from the active dataset.')
    if any(not item.text.strip() for item in inputs.customer_evidence):
        raise DocumentProblem('Remove empty evidence items or supply reviewed text for them.')
    return inputs


def redact_context(inputs,document,phrases):
    """Literal PM-requested redaction of text; preserve source/citation identifiers."""
    phrases=[phrase for phrase in phrases if phrase]
    def redact(value,key=''):
        if key in ('dataset_id','opportunity_id','record_id','evidence_ids','basis'):
            return value
        if isinstance(value,str):
            for phrase in phrases:
                value=value.replace(phrase,'[REDACTED]')
            return value
        if isinstance(value,list): return [redact(item) for item in value]
        if isinstance(value,dict): return {name:redact(item,name) for name,item in value.items()}
        return value
    return (PRDInputs.model_validate(redact(inputs.model_dump())),
            PRD.model_validate(redact(document.model_dump())) if document is not None else None)


def validate_citations(document, inputs):
    document=PRD.model_validate(document)
    allowed={item.record_id for item in inputs.customer_evidence}
    if not document.title.strip():
        raise DocumentProblem('The document needs a title.')
    for field in SECTION_TITLES:
        for item in getattr(document,field):
            if not item.text.strip():
                raise DocumentProblem('Remove empty section entries or write their content.')
            if not set(item.evidence_ids)<=allowed:
                raise DocumentProblem('The document cites an evidence ID that was not selected for this draft.')
            if item.basis=='Evidence' and not item.evidence_ids:
                raise DocumentProblem('Statements labelled Evidence require a selected source ID.')
            # Also check inline bracket references rather than trusting just metadata.
            inline=re.findall(r'\[Evidence:\s*([^\]]+)\]',item.text,flags=re.I)
            for references in inline:
                if not set(part.strip() for part in references.split(','))<=allowed:
                    raise DocumentProblem('An inline evidence reference is not among the selected source IDs.')
    return document


def manual_template(inputs):
    def statement(text,basis='PM input',ids=None):
        return Statement(text=text.strip() or 'TBD',basis=basis if text.strip() else 'TBD',evidence_ids=ids or [])
    values={field:[statement('TBD','TBD')] for field in SECTION_TITLES}
    for field,text in {'executive_summary':inputs.feature_name,'problem_statement':inputs.problem_statement,
                       'target_users':inputs.target_users,'goals':inputs.business_objective,
                       'success_metrics':inputs.success_metrics,'non_functional_requirements':inputs.constraints}.items():
        values[field]=[statement(text)]
    if inputs.customer_evidence:
        values['supporting_customer_evidence']=[statement(item.text,'Evidence',[item.record_id]) for item in inputs.customer_evidence]
    return PRD(title=f'{inputs.product_name + ": " if inputs.product_name else ""}{inputs.feature_name}',**values)


def meaningful(items):
    for item in items:
        text=item.text.strip()
        if item.basis=='TBD' or re.fullmatch(r'(?:tbd|unknown|n/?a|not supplied|to be determined|pending)[\s.!:;-]*',text,re.I):
            continue
        if len(re.findall(r'[A-Za-z0-9]+',text))>=3:
            return True
    return False


def completeness(document):
    checks={
      'Customer problem':meaningful(document.problem_statement),
      'Supporting evidence':meaningful(document.supporting_customer_evidence) and any(item.evidence_ids for item in document.supporting_customer_evidence),
      'Target users':meaningful(document.target_users),
      'Goals and non-goals':meaningful(document.goals) and meaningful(document.non_goals),
      'Functional requirements':meaningful(document.functional_requirements),
      'Acceptance criteria':meaningful(document.acceptance_criteria),
      'Success metrics':meaningful(document.success_metrics),
      'Risks':meaningful(document.risks_and_mitigation),
      'Edge cases':meaningful(document.edge_cases),
      'Experiment plan':meaningful(document.experiment_design),
    }
    return {'percentage':100*sum(checks.values())/len(checks),'checks':checks}


def save_document(store,inputs,document,document_id=None,confirmed=False,status='Draft',usage=None):
    document=validate_citations(document,inputs)
    if status not in ('Draft','Ready for Review','Reviewed'):
        raise DocumentProblem('Choose a valid draft status.')
    if document_id and document_id not in store['documents']:
        raise DocumentProblem('That draft is no longer available.')
    if document_id and not confirmed:
        raise DocumentProblem('Confirm saving a new version. The previous version will remain in history.')
    now=datetime.now(timezone.utc).isoformat()
    identifier=document_id or 'PRD-'+uuid.uuid4().hex[:12].upper()
    item=store['documents'].setdefault(identifier,{'document_id':identifier,'dataset_id':inputs.dataset_id,'created_at':now,'versions':[],'reviews':[]})
    if item['dataset_id']!=inputs.dataset_id:
        raise DocumentProblem('Drafts cannot mix source datasets.')
    version={'version':len(item['versions'])+1,'saved_at':now,'content':document.model_dump(),
             'inputs':inputs.model_dump(),'status':status,'usage':deepcopy(usage)}
    item['versions'].append(version)
    store['active_id']=identifier
    return item


def latest(item):
    return item['versions'][-1]


def delete_document(store,identifier,confirmed=False):
    if not confirmed:
        return False
    removed=store['documents'].pop(identifier,None)
    if store['active_id']==identifier:
        store['active_id']=None
    return removed is not None


def duplicate_document(store,identifier):
    source=store['documents'][identifier]
    version=latest(source)
    content=PRD.model_validate(version['content'])
    content.title+=' (copy)'
    return save_document(store,PRDInputs.model_validate(version['inputs']),content)


def to_markdown(document,inputs):
    literal=lambda value:re.sub(r'([\\`*_{}\[\]()<>#!|])',r'\\\1',str(value))
    lines=[f'# {literal(document.title)}','',f'Dataset: {literal(inputs.dataset_name)}',f'Opportunity: {literal(inputs.opportunity_id or "Manual / saved evidence")}','',
           'Working PRD: statements retain their evidence, PM input, assumption, or TBD labels. Human review is required.','']
    for field,title in SECTION_TITLES.items():
        lines.extend([f'## {title}',''])
        for item in getattr(document,field):
            lines.extend([f'- **{item.basis}:** {literal(item.text)}'+(' [Evidence: '+', '.join(literal(value) for value in item.evidence_ids)+']' if item.evidence_ids else ''),''])
        if not getattr(document,field):
            lines.extend(['TBD',''])
    return '\n'.join(lines)


def to_docx(document,inputs):
    try:
        doc=Document()
        section=doc.sections[0]
        section.page_width,section.page_height=Inches(8.5),Inches(11)
        section.top_margin=section.bottom_margin=section.left_margin=section.right_margin=Inches(1)
        for style_name in ('Normal','Title','Heading 1','Heading 2'):
            style=doc.styles[style_name]
            style.font.name='Times New Roman'
            style.font.size=Pt(12 if style_name=='Normal' else 18 if style_name=='Title' else 15)
            style.font.color.rgb=RGBColor(15,23,42)
            style.paragraph_format.space_after=Pt(6)
            style.paragraph_format.line_spacing=1.1
        doc.add_heading(document.title,0)
        doc.add_paragraph('Dataset: '+inputs.dataset_name)
        doc.add_paragraph('Opportunity: '+(inputs.opportunity_id or 'Manual / saved evidence'))
        doc.add_paragraph('Working PRD. Format and citations are checked; factual accuracy requires human review.')
        for field,title in SECTION_TITLES.items():
            doc.add_heading(title,1)
            for item in getattr(document,field):
                doc.add_paragraph(item.basis+': '+item.text,style='List Bullet')
                if item.evidence_ids:
                    doc.add_paragraph('Evidence IDs: '+', '.join(item.evidence_ids))
            if not getattr(document,field):
                doc.add_paragraph('TBD')
        output=BytesIO()
        doc.save(output)
        return output.getvalue()
    except Exception:
        raise DocumentProblem('Word export could not be prepared. Try Markdown or structured JSON while you review the draft.') from None


def export_draft(item):
    return json.dumps({'format':'productiq_prd','schema_version':1,'document':item},ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')


def import_draft(store,dataset_id,source_ids,data,confirmed=False):
    if len(data)>10*1024*1024:
        raise DocumentProblem('Draft imports must be 10 MB or smaller.')
    try:
        payload=json.loads(data.decode('utf-8-sig'))
        if payload['format']!='productiq_prd' or type(payload['schema_version']) is not int or payload['schema_version']!=1:
            raise ValueError()
        item=payload['document']
        identifier=item['document_id']
        versions=item['versions']
        if not isinstance(identifier,str) or not identifier.startswith('PRD-') or len(identifier)>80 or not isinstance(versions,list) or not 1<=len(versions)<=100:
            raise ValueError()
        if item['dataset_id']!=dataset_id:
            raise DocumentProblem('Select the original dataset before importing this draft.')
        staged={'document_id':identifier,'dataset_id':dataset_id,'created_at':str(item['created_at']),'versions':[],'reviews':[]}
        for number,version in enumerate(versions,1):
            context=validate_context(version['inputs'],dataset_id,source_ids)
            content=validate_citations(version['content'],context)
            if version['status'] not in ('Draft','Ready for Review','Reviewed'):
                raise ValueError()
            staged['versions'].append({'version':number,'saved_at':str(version['saved_at']),'content':content.model_dump(),
                                      'inputs':context.model_dump(),'status':version['status'],'usage':None})
        if identifier in store['documents'] and not confirmed:
            raise DocumentProblem('Confirm replacement of this existing draft before importing. Export it first to retain local edits.')
        # API usage/reviews from arbitrary JSON are intentionally not presented as measured data.
        store['documents'][identifier]=staged
        store['active_id']=identifier
        return staged
    except DocumentProblem:
        raise
    except (ValueError,TypeError,KeyError,UnicodeError,AttributeError,RecursionError,ValidationError):
        raise DocumentProblem('This draft could not be restored. Check its format, dataset, sections, evidence IDs, and version limits. Nothing was imported.') from None


def validate_challenge(review,inputs):
    review=Challenge.model_validate(review)
    allowed={item.record_id for item in inputs.customer_evidence}
    findings=review.findings+review.pre_mortem
    if {item.perspective for item in findings}!=set(PERSPECTIVES):
        raise DocumentProblem('The review did not cover all six requested perspectives. You can retry explicitly.')
    if not review.pre_mortem:
        raise DocumentProblem('The review did not include its pre-mortem.')
    if any(not set(item.evidence_ids)<=allowed for item in findings):
        raise DocumentProblem('The review cites evidence that was not selected.')
    return review


def local_challenge(document):
    missing=[label for label,done in completeness(document)['checks'].items() if not done]
    findings=[]
    for perspective in PERSPECTIVES:
        findings.append({'perspective':perspective,'severity':'High' if missing else 'Low',
           'finding':'Review missing sections' if missing else 'Validate the draft beyond completeness',
           'explanation':'Local checklist: missing '+', '.join(missing) if missing else 'Local checklist completion cannot establish evidence quality or product value.',
           'supporting_evidence_or_missing_information':'Missing document sections; no behavior or outcomes inferred.' if missing else 'External validation of customer needs and proposed outcomes is not established.',
           'recommended_improvement':'Complete the missing sections with explicit assumptions and measurable checks.' if missing else 'Review evidence quality and test the proposed solution with customers.',
           'evidence_ids':[]})
    pre=[dict(item,finding='Pre-mortem hypothesis: failure could follow from untested assumptions',
              explanation='Imagine this feature failed six months after launch. This is an investigation scenario, not a prediction.',
              recommended_improvement='Name a plausible failure condition from this perspective and define an early validation test.') for item in findings]
    return Challenge(findings=findings,pre_mortem=pre)
