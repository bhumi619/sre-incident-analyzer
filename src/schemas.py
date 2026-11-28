"""Data models for the incident analysis.

Every analysis the tool produces (from the LLM or from demo mode) must fit
these models. Pydantic rejects anything that does not, so the report
generator can trust its input.
"""
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

NOT_STATED = "Not stated in source"


class GapCategory(str, Enum):
    """Exact taxonomy from Section 6 of the assignment."""
    CHANGE = "Change management"
    TESTING = "Testing & validation"
    CONFIG = "Configuration management"
    ARCHITECTURE = "Architecture / blast radius"
    CAPACITY = "Capacity & load"
    DETECTION = "Detection & observability"
    RESPONSE = "Incident response & recovery"
    COMMUNICATION = "Communication"


class Provenance(str, Enum):
    """Keeps provider facts, our inferences and our advice separate."""
    CONFIRMED = "Provider-confirmed"
    INFERENCE = "Engineering inference"


class Evidence(BaseModel):
    """A supporting quote copied verbatim from the source report."""
    quote: str = Field(..., min_length=1)
    section: Optional[str] = None  # heading or section name, if known


class Summary(BaseModel):
    what_failed: str
    when: str = NOT_STATED
    duration: str = NOT_STATED
    affected: str = NOT_STATED
    evidence: List[Evidence] = []


class TimelineEvent(BaseModel):
    timestamp: str  # keep as written in the report (with timezone)
    stage: Literal["trigger", "detection", "mitigation", "recovery", "other"]
    event: str
    evidence: Optional[Evidence] = None


class WhyStep(BaseModel):
    level: int = Field(..., ge=1, le=5)
    question: str
    answer: str
    provenance: Provenance = Provenance.CONFIRMED
    evidence: Evidence  # mandatory for every Why


class Gap(BaseModel):
    category: GapCategory
    description: str
    provenance: Provenance = Provenance.CONFIRMED
    evidence: Optional[Evidence] = None


class CAPA(BaseModel):
    id: str
    type: Literal["Corrective", "Preventive"]
    action: str
    gap_addressed: GapCategory
    owner_role: str
    priority: Literal["P0", "P1", "P2"]
    verification: str  # must be measurable


class WhatIf(BaseModel):
    impact_on_saas: str
    preventive_actions: List[str] = Field(..., min_length=3, max_length=3)


class IncidentAnalysis(BaseModel):
    incident_id: str  # e.g. "aws-2025-10"
    provider: str
    title: str
    source_name: str
    summary: Summary
    timeline: List[TimelineEvent]
    five_whys: List[WhyStep] = Field(..., min_length=5, max_length=5)
    why_stop_reason: str  # why we stopped at a process/design cause
    gaps: List[Gap]
    capas: List[CAPA]
    what_if: WhatIf
    customer_side_notes: Optional[str] = None  # used for CrowdStrike
