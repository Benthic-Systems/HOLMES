"""Command-line entry point for the HOLMES offline planner.

Commands (no device, no network - the planner never spawns adb, never taps
and never enters a measured window):

    python -m holmes.cli run  --config config/example.json [--out PATH]
    python -m holmes.cli gate --config config/example.json --out-dir DIR

``run`` computes O1 for every declared composition x enemy scenario and
prints canonical, byte-identical-for-identical-inputs JSON.

``gate`` writes the gate constants FIRST, then runs V1..V8, then writes the
evidence bundle (inputs.csv, o1-results.json, gate-results.json,
gate-summary.md) and finally manifest.csv (self-excluded), printing the
manifest SHA-256. A FAIL is reported, never patched to pass.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import sys

from . import gate as gate_mod
from . import search
from .atlas import AtlasSnapshot
from .config import load_config, validate_config
from .model import EnemyScenario
from .objective import (
    DECISION_DATE,
    DECISION_SOURCE,
    OBJECTIVE_ID,
    OBJECTIVE_NAME,
    check_objective,
    ranking_policy,
)
from .roster import load_roster


def _scenario_factory(row):
    return EnemyScenario(
        scenario_id=row["id"],
        enemy_class=row["enemy_class"],
        attribute=row["attribute"],
        source=row["source"],
    )


def _build_atlas(config):
    frozen = config["frozen_data"]
    return AtlasSnapshot(
        constants_dir=frozen["atlas_constants_dir"],
        servant_dir=frozen["servant_nice_dir"],
        quest_dir=frozen["quest_nice_dir"],
        ce_dir=frozen["ce_dir"],
        facts_tsv=frozen["mechanics_facts_tsv"],
    )


def _load_everything(config_path):
    config = load_config(config_path)
    problems = validate_config(config)
    if problems:
        raise SystemExit("config invalid:\n  " + "\n  ".join(problems))
    check_objective(config)
    atlas = _build_atlas(config)
    roster = load_roster(config["roster_path"], atlas)
    return config, atlas, roster


def compute_run(config, atlas, roster):
    results = search.run(config, roster, atlas, _scenario_factory)
    return {
        "tool": "HOLMES",
        "planner": "offline team-composition planner (not a driver)",
        "objective": {
            "id": OBJECTIVE_ID,
            "name": OBJECTIVE_NAME,
            "single_objective": True,
            "weighted_sum": False,
            "decision_date": DECISION_DATE,
            "decision_source": DECISION_SOURCE,
        },
        "roster": [
            {
                "label": slot.label,
                "svt_id": slot.svt_id,
                "class_name": slot.class_name,
                "attribute": slot.attribute,
                "cards": list(slot.cards),
                "atk_displayed": slot.atk_displayed,
                "hp_displayed": slot.hp_displayed,
                "field_status": slot.field_status(),
            }
            for slot in roster
        ],
        "results": [result.as_dict() for result in results],
        "ranking": [
            {
                "composition_id": result.composition_id,
                "verdict": result.verdict,
                "o1_mean": result.o1["mean"] if result.o1 else None,
                "svt_ids": list(result.svt_ids),
            }
            for result in results
        ],
        "ranking_policy": ranking_policy(),
        "non_claims": [
            "no performance/FPS/stable-30/gauge/A-vs-B/promotion claim",
            "gauge restated only and unchanged: confidence 10% (6-25), score 45/100, "
            "canonical anim p90 [P1] 60.2 ms, target <= 33.3 ms",
            "O1 values are model expectations on declared frozen inputs, not measurements",
        ],
    }


def _canonical_json(data):
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def _sha256_bytes(data):
    return hashlib.sha256(data).hexdigest().upper()


def _write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return text.encode("utf-8")


def cmd_run(args):
    config, atlas, roster = _load_everything(args.config)
    output = _canonical_json(compute_run(config, atlas, roster))
    if args.out:
        _write_text(args.out, output)
    sys.stdout.write(output)
    return 0


def cmd_gate(args):
    config_path = os.path.abspath(args.config)
    config, atlas, roster = _load_everything(config_path)
    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)

    # 1. Constants FIRST, before any check runs.
    constants_text = gate_mod.constants_canonical_json()
    constants_path = os.path.join(out_dir, "gate-constants.json")
    constants_bytes = _write_text(constants_path, constants_text)
    constants_sha = _sha256_bytes(constants_bytes)

    # 2. Run V1..V8.
    gate_result = gate_mod.run_gate(atlas, config_path)

    # 3. O1 output on the same frozen inputs - ONLY when the gate passed.
    #    A FAIL is STOP (spec section 6.2): no ranking is generated, written
    #    or published from a failed gate.
    run_output = None
    if gate_result["overall"] == "PASS":
        run_output = compute_run(config, atlas, roster)

    # 4. Inputs: every frozen source actually read, plus roster and config.
    input_rows = [f.as_input_row("frozen Atlas/mechanics input") for f in atlas.inputs()]
    for path, role in ((config["roster_path"], "example roster"), (config_path, "config")):
        with open(path, "rb") as fh:
            data = fh.read()
        input_rows.append(
            {
                "role": role,
                "path": os.path.abspath(path),
                "bytes": len(data),
                "sha256": _sha256_bytes(data),
                "pinned": "n/a",
            }
        )
    inputs_text = _inputs_csv(input_rows)

    # 5. Evidence files (manifest last, self-excluded). Diagnostic evidence
    #    (constants, inputs, gate results, summary) is written on PASS and on
    #    FAIL alike; rankings are written only on PASS.
    written = [
        ("gate-constants.json", constants_bytes),
        ("inputs.csv", _write_text(os.path.join(out_dir, "inputs.csv"), inputs_text)),
    ]
    o1_path = os.path.join(out_dir, "o1-results.json")
    if run_output is not None:
        written.append(("o1-results.json", _write_text(o1_path, _canonical_json(run_output))))
    else:
        _supersede_stale_rankings(o1_path)
    written.extend(
        [
            ("gate-results.json", _write_text(os.path.join(out_dir, "gate-results.json"), _canonical_json(gate_result))),
            ("gate-summary.md", _write_text(os.path.join(out_dir, "gate-summary.md"), _summary_md(gate_result, constants_sha))),
        ]
    )
    manifest_rows = []
    for name, data in written:
        manifest_rows.append((name, len(data), _sha256_bytes(data)))
    manifest_path = os.path.join(out_dir, "manifest.csv")
    manifest_lines = ["file,bytes,sha256"] + ["%s,%d,%s" % row for row in manifest_rows]
    manifest_bytes = _write_text(manifest_path, "\n".join(manifest_lines) + "\n")

    sys.stdout.write(
        "gate %s%s\n"
        "constants_sha256 %s\n"
        "manifest.csv %s\n"
        % (
            gate_result["overall"],
            " - STOP" if gate_result["stop"] else "",
            constants_sha,
            _sha256_bytes(manifest_bytes),
        )
    )
    if run_output is None:
        sys.stdout.write("o1-results.json WITHHELD - gate did not pass (STOP)\n")
    for row in gate_result["results"]:
        sys.stdout.write("  %s %s\n" % (row["id"], row["verdict"]))
    return 0 if gate_result["overall"] == "PASS" else 1


SUPERSEDED_RANKINGS_NAME = "o1-results.superseded.json"


def _superseded_rankings_path(o1_path):
    """First free collision-safe name for a superseded ranking file.

    Deterministic (no clock, no RNG - the package stays time/RNG-free for
    V7): `o1-results.superseded.json`, then `.1`, `.2`, ... so every
    superseded ranking is preserved instead of overwritten.

    SINGLE-WRITER ASSUMPTION: the bundle directory has one writer (the gate
    command). The name is chosen against existing files without a lock, so
    two concurrent writers could still pick the same free name; concurrent
    writers of one output directory are out of scope.
    """
    directory = os.path.dirname(o1_path)
    candidate = os.path.join(directory, SUPERSEDED_RANKINGS_NAME)
    index = 0
    while os.path.exists(candidate):
        index += 1
        candidate = os.path.join(directory, "o1-results.superseded.%d.json" % index)
    return candidate


def _supersede_stale_rankings(o1_path):
    """Move a stale o1-results.json aside after a failed gate.

    A FAIL is STOP: no new rankings are generated, and rankings from an
    earlier run must not keep looking valid in the same bundle directory.
    Every stale file is preserved under an explicitly non-current,
    collision-safe name instead of being deleted or overwritten.
    """
    if not os.path.exists(o1_path):
        return None
    target = _superseded_rankings_path(o1_path)
    os.replace(o1_path, target)
    return target


def _inputs_csv(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=["role", "path", "bytes", "sha256", "pinned"], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def _summary_md(gate_result, constants_sha):
    lines = [
        "# HOLMES validation gate V1-V8 - summary",
        "",
        "- Constants SHA-256 (written before the run): `%s`" % constants_sha,
        "- Overall: **%s**%s" % (gate_result["overall"], " - STOP" if gate_result["stop"] else ""),
        "- Static, offline, no device. Any divergence is a FAIL and work stops.",
    ]
    if gate_result["stop"]:
        lines.append(
            "- Rankings WITHHELD: the gate did not pass, so no o1-results.json is written."
        )
    lines += [
        "",
        "| gate | verdict | arithmetic |",
        "|---|---|---|",
    ]
    for row in gate_result["results"]:
        arithmetic = row["arithmetic"].replace("|", "\\|")
        lines.append("| %s | %s | %s |" % (row["id"], row["verdict"], arithmetic))
    lines.append("")
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="holmes",
        description="HOLMES offline FGO team-composition planner (planner, not driver)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="compute O1 for the declared compositions")
    run_parser.add_argument("--config", required=True)
    run_parser.add_argument("--out", default=None)
    run_parser.set_defaults(func=cmd_run)
    gate_parser = sub.add_parser("gate", help="run the V1-V8 validation gate and write the evidence bundle")
    gate_parser.add_argument("--config", required=True)
    gate_parser.add_argument("--out-dir", required=True)
    gate_parser.set_defaults(func=cmd_gate)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
