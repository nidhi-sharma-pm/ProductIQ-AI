"""Single-call official Responses API integration, with exact preview and no retries."""
from dataclasses import dataclass,field
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import time
from dotenv import load_dotenv
from openai import OpenAI,AuthenticationError,PermissionDeniedError,RateLimitError,APITimeoutError,APIConnectionError,APIStatusError
from pydantic import ValidationError
from services.prd_models import PRD,SectionReplacement,Challenge,SECTION_TITLES
from services.prd_documents import DocumentProblem,validate_citations,validate_challenge
from services.runtime_config import paid_ai_enabled

ROOT=Path(__file__).resolve().parents[1]
# No raw customer payloads, credentials, or SDK debug request dumps in our logs.
logging.getLogger('openai').setLevel(logging.WARNING)
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpx2').setLevel(logging.WARNING)


@dataclass
class AISettings:
    api_key: str=field(default='',repr=False)
    allow_paid_api: bool=False
    model: str='gpt-6.3-astra'
    max_input_bytes: int=32000
    max_output_tokens: int=6000
    timeout: float=45.0
    input_price: float | None=None
    output_price: float | None=None
    pricing_model: str=''


def settings(secrets=None):
    load_dotenv(ROOT/'.env',override=False)
    def value(key,default=''):
        # Environment takes precedence. Never print either source.
        if os.environ.get(key):
            return os.environ[key]
        if secrets is not None:
            try:
                return secrets.get(key,default)
            except Exception:
                pass
        return default
    def numeric(key,default,minimum,maximum):
        try:
            result=float(value(key,str(default)))
            return result if math.isfinite(result) and minimum<=result<=maximum else default
        except (ValueError,TypeError):
            return default
    def price(key):
        try:
            result=float(value(key))
            return result if math.isfinite(result) and result>=0 else None
        except (ValueError,TypeError):
            return None
    return AISettings(api_key=str(value('OPENAI_API_KEY') or '').strip(),model=str(value('OPENAI_MODEL','gpt-6.3-astra') or 'gpt-6.3-astra').strip() or 'gpt-6.3-astra',
        allow_paid_api=paid_ai_enabled(secrets),
        max_input_bytes=int(numeric('PRODUCTIQ_MAX_INPUT_BYTES',32000,4000,64000)),
        max_output_tokens=int(numeric('PRODUCTIQ_MAX_OUTPUT_TOKENS',6000,1000,12000)),
        timeout=numeric('PRODUCTIQ_API_TIMEOUT',45,5,90),
        input_price=price('OPENAI_INPUT_USD_PER_MILLION'),output_price=price('OPENAI_OUTPUT_USD_PER_MILLION'),
        pricing_model=str(value('OPENAI_PRICING_MODEL')))


@dataclass
class PreparedRequest:
    task: str
    model: str
    messages: list
    output_schema: dict
    max_output_tokens: int
    fingerprint: str
    byte_count: int

    def preview(self):
        return {'model':self.model,'input':self.messages,'text_format_schema':self.output_schema,
                'max_output_tokens':self.max_output_tokens,'store':False,'tools':[],
                'note':'One Responses API request; no automatic retry. The schema is also sent to the model.'}


def prepare_request(config,inputs,task='generate',document=None,section=None):
    if task not in ('generate','challenge','section'):
        raise DocumentProblem('Unknown AI action.')
    if task in ('challenge','section') and document is None:
        raise DocumentProblem('Save or open a PRD before requesting this action.')
    if task=='section' and section not in SECTION_TITLES:
        raise DocumentProblem('Choose a valid PRD section.')
    schema=Challenge if task=='challenge' else SectionReplacement if task=='section' else PRD
    prompt_path=ROOT/'prompts'/('product_challenger_v1.txt' if task=='challenge' else 'prd_generation_v1.txt')
    user={'task':task,'inputs':inputs.model_dump()}
    if document is not None:
        user['document']=document.model_dump()
    if section:
        user['section']=section
    messages=[{'role':'system','content':prompt_path.read_text()},
              {'role':'user','content':json.dumps(user,ensure_ascii=False)}]
    budget=min(config.max_output_tokens,2200) if task=='section' else config.max_output_tokens
    payload={'model':config.model,'input':messages,'schema':schema.model_json_schema(),'max_output_tokens':budget,'store':False}
    serialized=json.dumps(payload,ensure_ascii=False,sort_keys=True).encode('utf-8')
    if len(serialized)>config.max_input_bytes:
        raise DocumentProblem(f'The request exceeds the {config.max_input_bytes:,}-byte input budget (including instructions and schema). Remove evidence or shorten the draft/context. Nothing was sent.')
    return PreparedRequest(task,config.model,messages,schema.model_json_schema(),budget,hashlib.sha256(serialized).hexdigest(),len(serialized))


def execute_request(config,request,inputs,confirmed_fingerprint,document=None,section=None,client=None):
    if not config.allow_paid_api:
        raise DocumentProblem('Paid AI calls are disabled by the app owner. Use manual mode. An API key or visitor confirmation alone cannot enable paid calls.')
    if not config.api_key:
        raise DocumentProblem('No OpenAI API key is configured. Use manual template mode or add a key locally.')
    if confirmed_fingerprint!=request.fingerprint:
        raise DocumentProblem('Review and confirm this exact request before sending it to OpenAI.')
    # Rebuild to reject stale consent or a request paired with different evidence.
    current=prepare_request(config,inputs,request.task,document,section)
    if current.fingerprint!=request.fingerprint:
        raise DocumentProblem('The inputs changed. Review and confirm the updated outgoing information.')
    schema=Challenge if request.task=='challenge' else SectionReplacement if request.task=='section' else PRD
    started=time.perf_counter()
    api=None
    try:
        api=client or OpenAI(api_key=config.api_key,base_url='https://api.openai.com/v1',timeout=config.timeout,max_retries=0)
        response=api.responses.parse(model=current.model,input=current.messages,text_format=schema,
            max_output_tokens=current.max_output_tokens,store=False)
        elapsed=time.perf_counter()-started
        if getattr(response,'status',None)!='completed':
            raise DocumentProblem('The AI response was incomplete. Shorten the inputs or adjust the output budget, then explicitly retry. Existing drafts are unchanged.')
        parsed=getattr(response,'output_parsed',None)
        if parsed is None:
            raise DocumentProblem('The model refused or returned no usable structured document. Revise the inputs or use manual mode; existing drafts are unchanged.')
        result=schema.model_validate(parsed)
        if request.task=='generate':
            result=validate_citations(result,inputs)
        elif request.task=='challenge':
            result=validate_challenge(result,inputs)
        else:
            candidate=document.model_copy(deep=True)
            setattr(candidate,section,result.items)
            validate_citations(candidate,inputs)
        measured=getattr(response,'usage',None)
        usage={'model':getattr(response,'model',None) or request.model,'response_time_seconds':elapsed,
               'input_tokens':getattr(measured,'input_tokens',None),'output_tokens':getattr(measured,'output_tokens',None),
               'total_tokens':getattr(measured,'total_tokens',None),'estimated_cost_usd':None,
               'validation_status':'Schema and selected evidence IDs passed; factual accuracy not established',
               'prompt_version':'1.0','task':request.task}
        if config.pricing_model==request.model and config.input_price is not None and config.output_price is not None and usage['input_tokens'] is not None and usage['output_tokens'] is not None:
            # Uses configured uncached input pricing as an estimate; no guessed rates.
            usage['estimated_cost_usd']=(usage['input_tokens']*config.input_price+usage['output_tokens']*config.output_price)/1_000_000
            usage['pricing_basis']='Explicitly configured per-million uncached input/output rates; actual billing may differ'
        return result,usage
    except DocumentProblem:
        raise
    except AuthenticationError:
        raise DocumentProblem('OpenAI could not authenticate. Check your local API key; manual mode remains available.') from None
    except PermissionDeniedError:
        raise DocumentProblem('This account cannot access the configured model. Check the model setting and account access.') from None
    except RateLimitError:
        raise DocumentProblem('OpenAI rate or account limits were reached. Check your account and retry explicitly later.') from None
    except (APITimeoutError,APIConnectionError):
        raise DocumentProblem('The AI service could not be reached in time. No draft was replaced. You can retry explicitly or use manual mode.') from None
    except (ValidationError,ValueError,TypeError):
        raise DocumentProblem('The AI output failed its structure or evidence checks. Existing drafts are unchanged; revise the inputs and retry explicitly.') from None
    except APIStatusError:
        raise DocumentProblem('The AI service returned an error. Check model availability or retry explicitly later. No credentials or server details are displayed.') from None
    except Exception:
        raise DocumentProblem('The AI request could not be completed safely. Existing drafts are unchanged. Use manual mode or retry explicitly.') from None
    finally:
        if client is None and api is not None:
            try:
                api.close()
            except Exception:
                pass
