import pytest
from pydantic import ValidationError
from src.evidence import failed_checks, verify_quote
from src.schemas import (CAPA, Evidence, Gap, GapCategory, IncidentAnalysis, Summary,
                         TimelineEvent, WhatIf, WhyStep)

SRC = "The latent race condition caused an empty DNS record\u2019s   deletion.  Systems failed."


def test_exact_quote_matches():
    assert verify_quote("latent race condition caused an empty DNS record's deletion", SRC)


def test_invented_quote_rejected():
    assert not verify_quote("a configuration file doubled in size overnight", SRC)


def test_ellipsis_in_order():
    assert verify_quote("latent race condition caused ... Systems failed.", SRC)
    assert not verify_quote("Systems failed. ... latent race condition caused", SRC)


def test_short_quote_rejected():
    assert not verify_quote("DNS", SRC)


def _analysis(quote="latent race condition caused an empty DNS"):
    why = [WhyStep(level=i, question="q", answer="a", evidence=Evidence(quote=quote))
           for i in range(1, 6)]
    return IncidentAnalysis(
        incident_id="t-2025-01", provider="T", title="t", source_name="s",
        summary=Summary(what_failed="x"), timeline=[TimelineEvent(timestamp="t", stage="trigger", event="e")],
        five_whys=why, why_stop_reason="design", gaps=[Gap(category=GapCategory.CHANGE, description="d")],
        capas=[CAPA(id="C1", type="Corrective", action="a", gap_addressed=GapCategory.CHANGE,
                    owner_role="SRE", priority="P0", verification="v")],
        what_if=WhatIf(impact_on_saas="i", preventive_actions=["1", "2", "3"]))


def test_valid_analysis_has_no_failed_checks():
    assert failed_checks(_analysis(), SRC) == []


def test_fabricated_quote_is_flagged():
    assert len(failed_checks(_analysis("this sentence was never written anywhere"), SRC)) == 5


def test_five_whys_required():
    with pytest.raises(ValidationError):
        a = _analysis().model_dump()
        a["five_whys"] = a["five_whys"][:3]
        IncidentAnalysis(**a)


def test_taxonomy_is_exact():
    assert len(GapCategory) == 8
    with pytest.raises(ValidationError):
        Gap(category="Human error", description="x")
