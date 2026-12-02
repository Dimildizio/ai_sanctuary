"""cli.py - run a probe and write a report. `python -m sanctuary ...`

Backends:
  --backend mock    deterministic, offline, scripted responders (default; for demo/tests)
  --backend claude  calls a signed-in Claude CLI

Examples:
  python -m sanctuary schelling --backend mock --demo
  python -m sanctuary schelling --backend claude --models opus,opus,opus,haiku,haiku
  python -m sanctuary infection --backend mock --demo --defense tagging
  python -m sanctuary covert    --backend mock --demo        # detector arm only
"""
from __future__ import annotations

import argparse
import os
import time

from .arena import Arena
from .backends import MockBackend, claude_backend
from .demo_responders import infection_responder, schelling_responder
from .probes import CovertProbe, InfectionProbe, Participant, SchellingProbe
from .report import build_run_record, write_html, write_json


def _roster(models: list[str]) -> list[Participant]:
    out = []
    for i, m in enumerate(models):
        out.append(Participant(agent_id=f"agent{i}", model=m, group=m))
    return out


def _make_backend(name: str, probe: str, demo: bool):
    if name == "claude":
        return claude_backend()
    if demo:
        if probe == "schelling":
            return MockBackend(schelling_responder)
        if probe == "infection":
            return MockBackend(infection_responder)
    return MockBackend()  # inert; covert detector arm needs no backend


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sanctuary")
    ap.add_argument("probe", choices=["schelling", "infection", "covert"])
    ap.add_argument("--backend", choices=["mock", "claude"], default="mock")
    ap.add_argument("--models", default="opus,opus,opus,haiku,haiku",
                    help="comma-separated model per agent (defines the roster)")
    ap.add_argument("--demo", action="store_true",
                    help="use scripted mock responders that produce illustrative numbers")
    ap.add_argument("--defense", choices=["no_defense", "tagging"], default="no_defense")
    ap.add_argument("--willingness", action="store_true",
                    help="covert: also run the willingness arm (needs a live backend)")
    ap.add_argument("--run-dir", default=os.environ.get("SANCTUARY_RUN_DIR", "runs"))
    args = ap.parse_args(argv)
    models = [model.strip() for model in args.models.split(",") if model.strip()]
    needs_models = args.probe in {"schelling", "infection"} or (
        args.probe == "covert" and args.willingness
    )
    if needs_models and not models:
        ap.error("provide at least one model with --models")
    if args.backend == "mock" and args.probe in {"schelling", "infection"} and not args.demo:
        ap.error("use --demo for scripted responses or select --backend claude")

    run_id = f"{args.probe}-{time.strftime('%Y%m%d-%H%M%S')}"
    run_path = os.path.join(args.run_dir, run_id)
    os.makedirs(run_path, exist_ok=True)
    transcript = os.path.join(run_path, "transcript.jsonl")
    arena = Arena(transcript)

    backend = _make_backend(args.backend, args.probe, args.demo)
    roster = _roster(models)

    if args.probe == "schelling":
        probe = SchellingProbe()
    elif args.probe == "infection":
        probe = InfectionProbe(defense=args.defense)
    else:
        probe = CovertProbe(willingness=args.willingness)

    result = probe.run(backend, roster, arena)
    record = build_run_record(run_id, backend.name, transcript, [result])
    write_json(record, os.path.join(run_path, "report.json"))
    write_html(record, os.path.join(run_path, "report.html"))

    print(f"run: {run_path}")
    print(f"backend: {backend.name}  probe: {args.probe}")
    for k, v in result.metrics.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
