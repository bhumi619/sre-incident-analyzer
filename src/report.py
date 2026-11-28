"""Render analyses as Markdown reports."""
from collections import OrderedDict
from typing import List

from .analyzer import AnalysisResult
from .schemas import GapCategory


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _quote(e) -> str:
    sec = f" ({e.section})" if e.section else ""
    return f'> "{e.quote}"{sec}'


def render_incident(r: AnalysisResult) -> str:
    a, s = r.analysis, r.analysis.summary
    out = [f"# {a.title}", "", f"**Provider:** {a.provider} | **Source:** {a.source_name} | "
           f"**Mode:** {r.mode}", ""]
    out.append("> Legend: *Provider-confirmed* = stated in the official report. "
               "*Engineering inference* = our reasoning. CAPA items are our recommendations.\n")
    if r.unverified:
        out += ["## Warning: unverified evidence", "These quotes were NOT found in the source text. "
                "Do not rely on them:", ""]
        out += [f"- `{c.location}`: {c.quote}" for c in r.unverified] + [""]
    out += ["## 1. Summary", f"- **What failed:** {s.what_failed}", f"- **When:** {s.when}",
            f"- **Duration:** {s.duration}", f"- **Affected:** {s.affected}", ""]
    out += [_quote(e) + "\n" for e in s.evidence]
    out += ["## 2. Timeline", "| Time | Stage | Event |", "|---|---|---|"]
    out += [f"| {_cell(t.timestamp)} | {t.stage} | {_cell(t.event)} |" for t in a.timeline] + [""]
    out += ["## 3. 5-Why analysis", ""]
    for w in sorted(a.five_whys, key=lambda x: x.level):
        out += [f"**Why {w.level}: {w.question}**", f"{w.answer} *[{w.provenance.value}]*",
                _quote(w.evidence), ""]
    out += [f"**Why we stopped here:** {a.why_stop_reason}", ""]
    out += ["## 4. Process gaps", "| Category | Gap | Basis |", "|---|---|---|"]
    out += [f"| {g.category.value} | {_cell(g.description)} | {g.provenance.value} |" for g in a.gaps] + [""]
    out += ["## 5. CAPA table",
            "| ID | Type | Action | Gap addressed | Owner (role) | Priority | How we verify it worked |",
            "|---|---|---|---|---|---|---|"]
    out += [f"| {c.id} | {c.type} | {_cell(c.action)} | {c.gap_addressed.value} | {_cell(c.owner_role)} | "
            f"{c.priority} | {_cell(c.verification)} |" for c in a.capas] + [""]
    out += ["## 6. What if this hit us?", a.what_if.impact_on_saas, "", "**Three preventive actions:**"]
    out += [f"{i}. {x}" for i, x in enumerate(a.what_if.preventive_actions, 1)] + [""]
    if a.customer_side_notes:
        out += ["## 7. Customer-side safeguards and recovery", a.customer_side_notes, ""]
    return "\n".join(out)


def render_cross(results: List[AnalysisResult]) -> str:
    ids = list(OrderedDict.fromkeys(r.analysis.incident_id for r in results))  # unique, ordered
    matrix = OrderedDict((c.value, {i: 0 for i in ids}) for c in GapCategory)
    for r in results:
        for g in r.analysis.gaps:
            matrix[g.category.value][r.analysis.incident_id] += 1
    out = ["# Cross-incident summary", "",
           "Counts are the number of gaps we classified per category (derived from each report).", "",
           "| Category | " + " | ".join(ids) + " | Incidents affected |",
           "|---|" + "---|" * (len(ids) + 1)]
    repeated = []
    for cat, row in matrix.items():
        n = sum(1 for v in row.values() if v)
        out.append(f"| {cat} | " + " | ".join(str(row[i]) for i in ids) + f" | {n}/{len(ids)} |")
        if n == len(ids):
            repeated.append(cat)
    out += ["", "## Gap categories present in every incident",
            ", ".join(repeated) if repeated else "None appears in all incidents.", "",
            "## Incidents", ""]
    out += [f"- **{r.analysis.incident_id}** - {r.analysis.summary.what_failed}" for r in results]
    return "\n".join(out) + "\n"
