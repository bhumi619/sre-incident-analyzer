"""Evidence validation: every quote must really exist in the source text.

This is the core anti-hallucination control. The LLM may only cite text
that appears (after light normalisation) in the report we gave it.
"""
import re
from dataclasses import dataclass
from typing import Iterator, List, Tuple

from .schemas import Evidence, IncidentAnalysis

MIN_QUOTE_CHARS = 15  # very short quotes match anything, so reject them
_TRANSLATE = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                            "\u2013": "-", "\u2014": "-", "\u00a0": " "})


def normalize(text: str) -> str:
    """Make matching tolerant to quotes, dashes, markdown marks and spacing."""
    text = text.translate(_TRANSLATE)
    text = re.sub(r"[*_`#>]", "", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def verify_quote(quote: str, source_text: str) -> bool:
    """True if the quote appears in the source.

    '...' or an ellipsis inside a quote means 'text omitted here'; each part
    must appear in the source, in the same order.
    """
    src = normalize(source_text)
    parts = [normalize(p) for p in re.split(r"\.\.\.|\u2026", quote)]
    parts = [p for p in parts if p]
    if not parts or any(len(p) < MIN_QUOTE_CHARS for p in parts):
        return False
    pos = 0
    for part in parts:
        idx = src.find(part, pos)
        if idx == -1:
            return False
        pos = idx + len(part)
    return True


@dataclass
class EvidenceCheck:
    location: str  # e.g. "five_whys[2]"
    quote: str
    ok: bool


def _iter_evidence(a: IncidentAnalysis) -> Iterator[Tuple[str, Evidence]]:
    for i, e in enumerate(a.summary.evidence):
        yield f"summary.evidence[{i}]", e
    for i, ev in enumerate(a.timeline):
        if ev.evidence:
            yield f"timeline[{i}]", ev.evidence
    for i, w in enumerate(a.five_whys):
        yield f"five_whys[{i}]", w.evidence
    for i, g in enumerate(a.gaps):
        if g.evidence:
            yield f"gaps[{i}]", g.evidence


def check_analysis(a: IncidentAnalysis, source_text: str) -> List[EvidenceCheck]:
    return [EvidenceCheck(loc, e.quote, verify_quote(e.quote, source_text))
            for loc, e in _iter_evidence(a)]


def failed_checks(a: IncidentAnalysis, source_text: str) -> List[EvidenceCheck]:
    return [c for c in check_analysis(a, source_text) if not c.ok]
