"""Strict, reusable structured outputs for documents and six review perspectives."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, create_model

SECTION_TITLES = {
 'executive_summary':'Executive Summary','problem_statement':'Problem Statement',
 'supporting_customer_evidence':'Supporting Customer Evidence','target_users':'Target Users',
 'why_now':'Why Now','goals':'Goals','non_goals':'Non-Goals','proposed_solution':'Proposed Solution',
 'alternative_solutions':'Alternative Solutions','user_stories':'User Stories',
 'functional_requirements':'Functional Requirements','non_functional_requirements':'Non-Functional Requirements',
 'user_journey':'User Journey','acceptance_criteria':'Acceptance Criteria','success_metrics':'Success Metrics',
 'guardrail_metrics':'Guardrail Metrics','edge_cases':'Edge Cases','dependencies':'Dependencies',
 'risks_and_mitigation':'Risks and Mitigation','experiment_design':'Experiment Design',
 'rollout_plan':'Rollout Plan','open_questions':'Open Questions',
}
PERSPECTIVES = ('Senior Product Manager','Engineering','Design and UX','Data Analytics','Business Strategy','QA and Risk')
BASES = ('Evidence','PM input','Assumption','TBD')


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid',strict=True,validate_assignment=True,revalidate_instances='always')


class Statement(StrictModel):
    text: str
    basis: Literal['Evidence','PM input','Assumption','TBD']
    evidence_ids: list[str]


# Every named section is required, including lists of stories and requirements.
PRD = create_model('PRD', __base__=StrictModel, title=(str,...),
                   **{field:(list[Statement],...) for field in SECTION_TITLES})


class EvidenceInput(StrictModel):
    record_id: str
    text: str


class PRDInputs(StrictModel):
    dataset_id: str
    dataset_name: str
    opportunity_id: str | None
    product_name: str
    feature_name: str
    problem_statement: str
    target_users: str
    business_objective: str
    constraints: str
    additional_context: str
    success_metrics: str
    customer_evidence: list[EvidenceInput]


class SectionReplacement(StrictModel):
    items: list[Statement]


class Finding(StrictModel):
    perspective: Literal['Senior Product Manager','Engineering','Design and UX','Data Analytics','Business Strategy','QA and Risk']
    severity: Literal['Critical','High','Medium','Low']
    finding: str
    explanation: str
    supporting_evidence_or_missing_information: str
    recommended_improvement: str
    evidence_ids: list[str]


class Challenge(StrictModel):
    findings: list[Finding]
    pre_mortem: list[Finding]
