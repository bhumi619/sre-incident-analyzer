import json
from src.analyzer import analyze_demo, analyze_with_llm
from src.report import render_cross, render_incident
from tests.test_schemas_evidence import SRC, _analysis

GOOD = _analysis().model_dump(mode="json")
BAD = _analysis("this sentence was never written anywhere").model_dump(mode="json")


class FakeLLM:
    def __init__(self, outputs):
        self.outputs, self.prompts = list(outputs), []

    def generate(self, system, user):
        self.prompts.append(user)
        return self.outputs.pop(0)


def test_retry_fixes_bad_quotes():
    llm = FakeLLM([BAD, GOOD])
    r = analyze_with_llm(SRC, "t-2025-01", llm)
    assert r.unverified == [] and len(llm.prompts) == 2
    assert "do NOT appear verbatim" in llm.prompts[1]


def test_persistent_bad_quotes_are_surfaced():
    r = analyze_with_llm(SRC, "t-2025-01", FakeLLM([BAD, BAD, BAD]))
    assert len(r.unverified) == 5
    assert "Warning: unverified evidence" in render_incident(r)


def test_schema_error_retried():
    r = analyze_with_llm(SRC, "t-2025-01", FakeLLM([{"bad": 1}, GOOD]))
    assert r.unverified == []


def test_demo_mode(tmp_path):
    p = tmp_path / "x.demo.json"
    p.write_text(json.dumps(GOOD))
    assert analyze_demo(SRC, p).mode == "demo"


def test_report_has_all_sections():
    md = render_incident(analyze_demo(SRC, _write(GOOD)))
    for h in ["## 1. Summary", "## 2. Timeline", "## 3. 5-Why", "## 4. Process gaps",
              "## 5. CAPA table", "## 6. What if"]:
        assert h in md


def _write(data):
    import tempfile, pathlib
    p = pathlib.Path(tempfile.mkdtemp()) / "d.json"
    p.write_text(json.dumps(data))
    return p


def test_cross_summary_flags_repeats():
    r1 = analyze_demo(SRC, _write(GOOD))
    r2 = analyze_demo(SRC, _write({**GOOD, "incident_id": "t-2025-02"}))
    assert "Change management" in render_cross([r1, r2]).split("every incident")[1]
