"""Turn source text into a validated IncidentAnalysis.

Two modes:
  * LLM mode  - calls Claude with a forced tool call so the output follows our schema.
  * Demo mode - loads a pre-made JSON file (incidents/<id>.demo.json); works with no API key.
In both modes every quote is checked against the source text (src/evidence.py).
"""
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Protocol

from pydantic import ValidationError

from .evidence import EvidenceCheck, failed_checks
from .ingest import SourceDocument
from .schemas import IncidentAnalysis

log = logging.getLogger(__name__)
MAX_SOURCE_CHARS = 150_000
TAXONOMY = ("Change management; Testing & validation; Configuration management; "
            "Architecture / blast radius; Capacity & load; Detection & observability; "
            "Incident response & recovery; Communication")

SYSTEM_PROMPT = f"""You are a senior SRE analysing ONE official post-incident report.
Rules:
1. Use ONLY facts in the report. If something is missing, write "Not stated in source".
2. Every quote in an 'evidence' field must be copied EXACTLY (character for character) from the report.
   Never paraphrase inside a quote. Use '...' to skip text. Quotes must be at least 15 characters.
3. five_whys: exactly 5 steps, from the user-visible symptom down to a systemic PROCESS or DESIGN cause.
   Never stop at 'human error'. Each step needs its own evidence quote.
   Mark a step 'Engineering inference' if the report does not state it directly.
4. Gap categories must be exactly one of: {TAXONOMY}.
5. CAPAs: specific, with a measurable 'verification'. Mark type Corrective (fixes this failure) or
   Preventive (stops the class of failure). Prefer actions the report itself commits to; add ours as new items.
6. Timestamps: copy as written, with timezone. Do not convert or guess.
7. what_if: describe the impact on a SaaS company depending on this provider, plus exactly 3 preventive actions.
Submit the result by calling the submit_analysis tool."""


class LLM(Protocol):
    def generate(self, system: str, user: str) -> Dict: ...


class AnthropicLLM:
    """Calls Claude and forces structured output through a tool schema."""

    def __init__(self, api_key: str, model: Optional[str] = None):
        import anthropic  # imported lazily so demo mode works without the package
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    def generate(self, system: str, user: str) -> Dict:
        resp = self.client.messages.create(
            model=self.model, max_tokens=8000, system=system,
            messages=[{"role": "user", "content": user}],
            tools=[{"name": "submit_analysis", "description": "Submit the structured analysis",
                    "input_schema": IncidentAnalysis.model_json_schema()}],
            tool_choice={"type": "tool", "name": "submit_analysis"},
        )
        for block in resp.content:
            if block.type == "tool_use":
                return block.input
        raise RuntimeError("Model did not return a tool call")


@dataclass
class AnalysisResult:
    analysis: IncidentAnalysis
    unverified: List[EvidenceCheck] = field(default_factory=list)  # quotes not found in source
    mode: str = "llm"


def merge_sources(docs: List[SourceDocument]) -> str:
    """Join several documents (e.g. CrowdStrike preliminary + RCA) with clear headers."""
    return "\n\n".join(f"=== SOURCE: {d.name} ===\n{d.text}" for d in docs)


def _prompt(source_text: str, incident_id: str, extra: str = "") -> str:
    return (f"Incident id: {incident_id}\n{extra}\n\n<report>\n"
            f"{source_text[:MAX_SOURCE_CHARS]}\n</report>")


def analyze_with_llm(source_text: str, incident_id: str, llm: LLM, max_retries: int = 2) -> AnalysisResult:
    """Ask the LLM; if schema or quotes are wrong, tell it exactly what failed and retry."""
    extra, last_analysis, last_failed = "", None, []
    for attempt in range(max_retries + 1):
        raw = llm.generate(SYSTEM_PROMPT, _prompt(source_text, incident_id, extra))
        try:
            analysis = IncidentAnalysis.model_validate(raw)
        except ValidationError as exc:
            log.warning("Attempt %d: schema error", attempt + 1)
            extra = f"Your previous output failed schema validation:\n{exc}\nFix it."
            continue
        failed = failed_checks(analysis, source_text)
        last_analysis, last_failed = analysis, failed
        if not failed:
            return AnalysisResult(analysis, [], "llm")
        log.warning("Attempt %d: %d quotes not found in source", attempt + 1, len(failed))
        bad = "\n".join(f"- {c.location}: {c.quote!r}" for c in failed)
        extra = ("These quotes do NOT appear verbatim in the report. Replace each with an exact "
                 f"quote from the report:\n{bad}")
    if last_analysis is None:
        raise RuntimeError("LLM never produced a schema-valid analysis")
    return AnalysisResult(last_analysis, last_failed, "llm")  # surfaced as warnings in the report


def analyze_demo(source_text: str, demo_path: Path) -> AnalysisResult:
    """Load a prepared analysis and still verify its quotes against the source."""
    if not demo_path.exists():
        raise FileNotFoundError(
            f"No demo file at {demo_path}. Set ANTHROPIC_API_KEY to analyse this report with the LLM.")
    analysis = IncidentAnalysis.model_validate(json.loads(demo_path.read_text(encoding="utf-8")))
    return AnalysisResult(analysis, failed_checks(analysis, source_text), "demo")
