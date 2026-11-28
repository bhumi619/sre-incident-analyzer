"""Command line entry point.

Example:
  python -m src.cli --id aws-2025-10 --input incidents/aws-2025-10.md
  python -m src.cli --id crowdstrike-2024-07 --input incidents/a.md incidents/b.pdf
  python -m src.cli --cross          # build cross-incident summary from output/*.json
"""
import argparse
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .analyzer import (AnalysisResult, AnthropicLLM, analyze_demo, analyze_with_llm, merge_sources)
from .ingest import IngestError, from_file, from_url
from .report import render_cross, render_incident
from .schemas import IncidentAnalysis

OUT = Path("output")


def run_one(incident_id: str, inputs, demo: bool) -> AnalysisResult:
    docs = [from_url(i) if i.startswith("http") else from_file(i) for i in inputs]
    text = merge_sources(docs)
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if demo or not api_key:
        result = analyze_demo(text, Path("incidents") / f"{incident_id}.demo.json")
    else:
        result = analyze_with_llm(text, incident_id, AnthropicLLM(api_key))
    OUT.mkdir(exist_ok=True)
    (OUT / f"{incident_id}.md").write_text(render_incident(result), encoding="utf-8")
    (OUT / f"{incident_id}.json").write_text(result.analysis.model_dump_json(indent=2), encoding="utf-8")
    return result


def run_cross() -> None:
    results = [AnalysisResult(IncidentAnalysis.model_validate_json(p.read_text(encoding="utf-8")))
               for p in sorted(OUT.glob("*.json"))]
    if not results:
        sys.exit("No output/*.json files yet. Analyse at least one incident first.")
    (OUT / "cross-incident-summary.md").write_text(render_cross(results), encoding="utf-8")


def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(description="Post-incident report analyser")
    p.add_argument("--id", help="e.g. aws-2025-10")
    p.add_argument("--input", nargs="+", help="file paths or URLs")
    p.add_argument("--demo", action="store_true", help="use incidents/<id>.demo.json, no API key")
    p.add_argument("--cross", action="store_true", help="build cross-incident summary")
    args = p.parse_args()
    try:
        if args.cross:
            run_cross()
        elif args.id and args.input:
            r = run_one(args.id, args.input, args.demo)
            print(f"Wrote output/{args.id}.md ({len(r.unverified)} unverified quotes)")
        else:
            p.error("give --id and --input, or --cross")
    except (IngestError, FileNotFoundError, RuntimeError) as exc:
        sys.exit(f"Error: {exc}")


if __name__ == "__main__":
    main()
