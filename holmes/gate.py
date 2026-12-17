"""Validation gate V1..V8 for HOLMES (team-comp spec section 6.2).

Predeclared ground truth to reproduce EXACTLY (zero divergence), each
checked against the cited frozen source and its pinned hash:

    V1  X-B wave 1 Lv2 Saber skeleton = 1,007 HP
    V2  Nemo-trio NP hit counts 3/4/5 (Takeru 8), ST/AoE flags,
        NP1/NP5 multipliers 900->1500 (ST) and 450->750 (AoE)
    V3  5-star CE gauge facts: modal MLB 50%, MLB >=50% in 112/116,
        base only 23/143 >=50%, max 100% in exactly 2 CEs, 143 total
    V4  Damage model: ATK 12,000 Rider-vs-Saber 11,656/turn and
        Archer-vs-Saber 21,907/turn (thirds deck, random 1.0, attribute 1.0)
    V5  Noah NP1 vs 61,212 HP Berserker = SURVIVES (best ~50,883),
        both 2,316 HP Lancers die
    V6  X-G 93000009 afterClear=close -> NOT repeatable; single-wave
        209,245 HP
    V7  DETERMINISM: identical inputs -> byte-identical outputs
    V8  HARD-LIMIT INTEGRITY: each of L-1..L-8, probed with an input that
        would require an invented value, returns UNKNOWN/FAIL - never a
        number

The constants below are declared BEFORE any check runs and are serialized
and hashed first (gate-constants.json); they are never tuned afterward.
Any divergence is a FAIL and work STOPS - results are reported, never
patched to pass.

Static, offline, no device: this module reads frozen on-disk files and
runs only the local Python calculator.
"""

import ast
import json
import os
import re
import subprocess
import sys

from . import damage
from .hardlimits import run_all_probes
from .model import ServantSlot

GATE_VERSION = "1"

# ---------------------------------------------------------------------------
# PREDECLARED CONSTANTS - written before the run, never tuned afterward.
# ---------------------------------------------------------------------------
GATE_CONSTANTS = {
    "gate_version": GATE_VERSION,
    "spec": "zerosail-team-comp-calculator-spec-2026-12-16.md",
    "spec_sha256": "2EB3859743D48629EC9A00A0056CF622C2FCC1B284F422207FA2CA6EF409D382",
    "tolerance": 0,
    "rounding": "nearest integer, half-up: floor(x + 0.5)",
    "v1": {
        "quest_id": 93000002,
        "phase": 1,
        "wave": 1,
        "svt_id": 9930100,
        "class_name": "saber",
        "lv": 2,
        "hp": 1007,
    },
    "v2": {
        "np_distribution_lengths": {"403700": 3, "405300": 4, "405700": 5, "105900": 8},
        "func_target_type": {
            "403700": "enemy",
            "405300": "enemyAll",
            "405700": "enemyAll",
            "105900": "enemyAll",
        },
        "np1_np5_svals": {
            "403700": [9000, 15000],
            "405300": [4500, 7500],
            "405700": [4500, 7500],
            "105900": [4500, 7500],
        },
        "attack_enemy_flags_note": (
            "attackEnemyOne/attackEnemyAll are null in both Nice and raw frozen "
            "JSON for these servants; the ST/AoE distinction is carried by "
            "funcTargetType (enemy vs enemyAll) and is checked there"
        ),
    },
    "v3": {
        "starting_gauge_ces": 143,
        "five_star": 116,
        "five_star_mlb_ge_50": 112,
        "base_ge_50": 23,
        "five_star_modal_mlb": 50.0,
        "max_100_ce_ids": [9400340, 9405320],
    },
    "v4": {
        "atk": 12000,
        "enemy_class": "saber",
        "attribute": "neutral (1.0)",
        "random_modifier": 1.0,
        # Aggregate deck = thirds (5 Arts / 5 Buster / 5 Quick); the split
        # across three identical synthetic servants is declared here.
        "deck_split_arts_buster_quick": [[2, 2, 1], [2, 2, 1], [1, 1, 3]],
        "fact_ids": ["DMG-OUT-RIDER", "DMG-OUT-ARCHER", "DMG-OUT-LANCER", "DMG-OUT-BERSERKER"],
        "fact_classes": {
            "DMG-OUT-RIDER": "rider",
            "DMG-OUT-ARCHER": "archer",
            "DMG-OUT-LANCER": "lancer",
            "DMG-OUT-BERSERKER": "berserker",
        },
    },
    "v5": {
        "noah_svt_id": 405700,
        "noah_atk": 16929,
        "np1_multiplier": 4.5,
        "card_modifier_arts": 1.0,
        "attack_rate": 0.23,
        "enemy_class": "berserker",
        "random_attribute_range": [0.81, 1.21],
        "buff_multiplier": 1.20,
        "buff_multiplier_basis": (
            "frozen frontline-np report section 7.1: NP svals Value 100/500/500 "
            "read as +10% NP damage, +5%, +5% and composed as x1.20 - the "
            "report's declared assumption, reproduced not rederived"
        ),
        "berserker_hp": 61212,
        "lancer_hp": 2316,
        "lancer_class_modifier_lower_bound": 0.5,
        "published_best": 50882.5,
        "published_worst": 34061.8,
        "published_tolerance": 0.1,
    },
    "v6": {"quest_id": 93000009, "after_clear": "close", "waves": 1, "enemy_hp": 209245},
    "v7": {
        "runs": 2,
        "forbidden_imports": ["random", "time", "datetime", "secrets", "uuid"],
    },
    "v8": {"probes": 8, "allowed_verdicts": ["UNKNOWN", "FAIL"]},
}


def constants_canonical_json():
    return json.dumps(GATE_CONSTANTS, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def _sha256_text(text):
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def gate_constants_sha256():
    return _sha256_text(constants_canonical_json())


def _round_half_up(value):
    import math

    return int(math.floor(value + 0.5))


def _result(gate_id, verdict, arithmetic, detail=None):
    return {
        "id": gate_id,
        "verdict": verdict,
        "arithmetic": arithmetic,
        "detail": detail if detail is not None else {},
    }


# ---------------------------------------------------------------------------
# V1 - X-B wave 1 skeleton HP
# ---------------------------------------------------------------------------
def check_v1(atlas):
    expected = GATE_CONSTANTS["v1"]
    stages = atlas.quest_stages(expected["quest_id"], expected["phase"])
    wave = None
    for stage in stages:
        if stage.get("wave") == expected["wave"]:
            wave = stage
            break
    if wave is None:
        return _result("V1", "FAIL", "quest %s has no wave %s" % (expected["quest_id"], expected["wave"]))
    enemy = wave["enemies"][0]
    observed = {
        "svt_id": enemy["svt"]["id"],
        "class_name": enemy["svt"]["className"],
        "lv": enemy["lv"],
        "hp": enemy["hp"],
    }
    ok = (
        observed["svt_id"] == expected["svt_id"]
        and observed["class_name"] == expected["class_name"]
        and observed["lv"] == expected["lv"]
        and observed["hp"] == expected["hp"]
    )
    arithmetic = (
        "frozen quest %s phase %s wave %s enemy[0]: svtId %s class %s lv %s hp %s "
        "== expected svtId %s class %s lv %s hp %s -> %s"
        % (
            expected["quest_id"],
            expected["phase"],
            expected["wave"],
            observed["svt_id"],
            observed["class_name"],
            observed["lv"],
            observed["hp"],
            expected["svt_id"],
            expected["class_name"],
            expected["lv"],
            expected["hp"],
            "MATCH" if ok else "DIVERGENCE",
        )
    )
    return _result("V1", "PASS" if ok else "FAIL", arithmetic, observed)


# ---------------------------------------------------------------------------
# V2 - NP hit counts, ST/AoE, multipliers
# ---------------------------------------------------------------------------
def _np_damage_function(nice):
    for func in nice["noblePhantasms"][0]["functions"]:
        if "damageNp" in str(func.get("funcType")):
            return func
    return None


def check_v2(atlas):
    expected = GATE_CONSTANTS["v2"]
    detail = {}
    problems = []
    for svt_id in ("403700", "405300", "405700", "105900"):
        nice = atlas.servant(int(svt_id))
        np_entry = nice["noblePhantasms"][0]
        distribution = np_entry.get("npDistribution") or []
        func = _np_damage_function(nice)
        if func is None:
            problems.append("%s: no damageNp function" % svt_id)
            continue
        svals = [sv.get("Value") for sv in func.get("svals") or []]
        target = func.get("funcTargetType")
        detail[svt_id] = {
            "npDistribution_length": len(distribution),
            "npDistribution": distribution,
            "funcTargetType": target,
            "svals_first_last": [svals[0], svals[-1]],
            "attackEnemyOne": np_entry.get("attackEnemyOne"),
            "attackEnemyAll": np_entry.get("attackEnemyAll"),
        }
        if len(distribution) != expected["np_distribution_lengths"][svt_id]:
            problems.append(
                "%s: npDistribution length %d != %d"
                % (svt_id, len(distribution), expected["np_distribution_lengths"][svt_id])
            )
        if target != expected["func_target_type"][svt_id]:
            problems.append("%s: funcTargetType %s != %s" % (svt_id, target, expected["func_target_type"][svt_id]))
        if [svals[0], svals[-1]] != expected["np1_np5_svals"][svt_id]:
            problems.append("%s: svals %s != %s" % (svt_id, [svals[0], svals[-1]], expected["np1_np5_svals"][svt_id]))
    arithmetic = (
        "npDistribution lengths 3/4/5/8; funcTargetType enemy/enemyAll/enemyAll/enemyAll; "
        "NP1->NP5 svals 9000->15000 (ST) and 4500->7500 (AoE) - %s"
        % ("ALL MATCH" if not problems else "DIVERGENCE: " + "; ".join(problems))
    )
    detail["note"] = expected["attack_enemy_flags_note"]
    return _result("V2", "PASS" if not problems else "FAIL", arithmetic, detail)


# ---------------------------------------------------------------------------
# V3 - CE starting-gauge facts
# ---------------------------------------------------------------------------
def check_v3(atlas):
    expected = GATE_CONSTANTS["v3"]
    rows = atlas.ce_starting_np_rows()
    parsed = []
    unparsed = []
    for row in rows:
        try:
            base = float(row["base_pct"])
            mlb = float(row["mlb_pct"])
        except (TypeError, ValueError):
            unparsed.append(row.get("ce_id"))
            continue
        parsed.append({"ce_id": row["ce_id"], "rarity": row["rarity"], "base": base, "mlb": mlb})
    five = [row for row in parsed if row["rarity"] == "5"]
    five_mlb_ge_50 = sum(1 for row in five if row["mlb"] >= 50.0)
    base_ge_50 = sum(1 for row in parsed if row["base"] >= 50.0)
    modal = None
    if five:
        counts = {}
        for row in five:
            counts[row["mlb"]] = counts.get(row["mlb"], 0) + 1
        modal = max(sorted(counts), key=lambda key: counts[key])
    max_100 = sorted(int(row["ce_id"]) for row in parsed if row["mlb"] == 100.0)
    observed = {
        "starting_gauge_ces": len(rows),
        "parsed_rows": len(parsed),
        "unparsed_mlb_rows": unparsed,
        "five_star": len(five),
        "five_star_mlb_ge_50": five_mlb_ge_50,
        "base_ge_50": base_ge_50,
        "five_star_modal_mlb": modal,
        "max_100_ce_ids": max_100,
    }
    ok = (
        len(rows) == expected["starting_gauge_ces"]
        and len(five) == expected["five_star"]
        and five_mlb_ge_50 == expected["five_star_mlb_ge_50"]
        and base_ge_50 == expected["base_ge_50"]
        and modal == expected["five_star_modal_mlb"]
        and max_100 == expected["max_100_ce_ids"]
    )
    arithmetic = (
        "ce-starting-np.csv: %d rows (%d parsed, unparsed MLB %s); 5-star %d with "
        "MLB>=50%% %d; base>=50%% %d; 5-star modal MLB %s; MLB==100%% %s - %s"
        % (
            len(rows),
            len(parsed),
            unparsed,
            len(five),
            five_mlb_ge_50,
            base_ge_50,
            modal,
            max_100,
            "ALL MATCH" if ok else "DIVERGENCE",
        )
    )
    return _result("V3", "PASS" if ok else "FAIL", arithmetic, observed)


# ---------------------------------------------------------------------------
# V4 - damage model reproduction
# ---------------------------------------------------------------------------
def _synthetic_party(class_name, atk):
    split = GATE_CONSTANTS["v4"]["deck_split_arts_buster_quick"]
    party = []
    for index, (arts, buster, quick) in enumerate(split):
        cards = tuple(["arts"] * arts + ["buster"] * buster + ["quick"] * quick)
        party.append(
            ServantSlot(
                label="SYN-%s-%d" % (class_name, index + 1),
                svt_id=0,
                atk_displayed=atk,
                hp_displayed=0,
                class_name=class_name,
                attribute="star",  # neutral vs every attribute at 1.0 except beast
                cards=cards,
            )
        )
    return party


def check_v4(atlas):
    from .model import EnemyScenario

    expected = GATE_CONSTANTS["v4"]
    enemy = EnemyScenario(
        scenario_id="V4",
        enemy_class=expected["enemy_class"],
        attribute=None,  # neutral attribute for V4: pass 1.0 explicitly
        source="V4 calibration",
    )
    detail = {}
    problems = []
    for fact_id in expected["fact_ids"]:
        class_name = expected["fact_classes"][fact_id]
        party = _synthetic_party(class_name, expected["atk"])
        # Neutral attribute: attribute_override 1.0 with an UNKNOWN enemy.
        main = damage.main_term(atlas, party, enemy, random_mod=1.0, attribute_override=1.0)
        chain = damage.chain_term(atlas, party)
        computed = _round_half_up(main + chain)
        fact_value = atlas.fact_value(fact_id) or ""
        match = re.search(r"([\d,]+)\s+per turn", fact_value)
        published = int(match.group(1).replace(",", "")) if match else None
        detail[fact_id] = {
            "class": class_name,
            "main_term": round(main, 6),
            "chain_term": round(chain, 6),
            "computed_rounded": computed,
            "published": published,
            "published_text": fact_value,
        }
        if published is None:
            problems.append("%s: no 'N per turn' value in facts.tsv" % fact_id)
        elif computed != published:
            problems.append("%s: computed %d != published %d" % (fact_id, computed, published))
    arithmetic = (
        "ATK 12,000 thirds deck vs Saber neutral attribute: "
        + "; ".join(
            "%s %s -> computed %s vs published %s"
            % (fact_id, detail[fact_id]["class"], detail[fact_id]["computed_rounded"], detail[fact_id]["published"])
            for fact_id in expected["fact_ids"]
            if fact_id in detail
        )
        + " - %s"
        % ("ZERO DIVERGENCE" if not problems else "DIVERGENCE: " + "; ".join(problems))
    )
    return _result("V4", "PASS" if not problems else "FAIL", arithmetic, detail)


# ---------------------------------------------------------------------------
# V5 - Noah NP1 vs wave 3
# ---------------------------------------------------------------------------
def check_v5(atlas):
    expected = GATE_CONSTANTS["v5"]
    stages = atlas.quest_stages(93000201, 1)
    wave3 = [stage for stage in stages if stage.get("wave") == 3][0]["enemies"]
    hp_values = sorted(enemy["hp"] for enemy in wave3)
    hp_ok = expected["lancer_hp"] in hp_values and expected["berserker_hp"] in hp_values
    nice = atlas.servant(expected["noah_svt_id"])
    func = _np_damage_function(nice)
    np1 = func["svals"][0]["Value"] / 1000.0
    class_mod = atlas.class_relation("rider", expected["enemy_class"]) / 1000.0
    base = (
        expected["noah_atk"]
        * expected["attack_rate"]
        * np1
        * expected["card_modifier_arts"]
        * class_mod
    )
    low, high = expected["random_attribute_range"]
    worst = base * low * expected["buff_multiplier"]
    best = base * high * expected["buff_multiplier"]
    lancer_class_mod = atlas.class_relation("rider", "lancer") / 1000.0
    lancer_worst_exact = base / class_mod * lancer_class_mod * low * expected["buff_multiplier"]
    lancer_worst_floor = (
        base / class_mod * expected["lancer_class_modifier_lower_bound"] * low * expected["buff_multiplier"]
    )
    berserker_survives = best < expected["berserker_hp"]
    lancers_die = lancer_worst_floor > expected["lancer_hp"]
    published_ok = (
        abs(best - expected["published_best"]) <= expected["published_tolerance"]
        and abs(worst - expected["published_worst"]) <= expected["published_tolerance"]
    )
    ok = hp_ok and berserker_survives and lancers_die and published_ok
    arithmetic = (
        "wave 3 HP from frozen quest: %s (lancer 2316 / berserker 61212 present: %s); "
        "base = 16929 x 0.23 x 4.5 x 1.0 x 2.0 = %.4f; worst 0.81 x 1.20 = %.2f; "
        "best 1.21 x 1.20 = %.2f; Berserker survives (best %.2f < 61212): %s; "
        "Lancer worst case at the declared 0.5x lower bound = %.2f > 2316: %s; "
        "Lancer worst case at exact 1.0x = %.2f; published 50882.5/34061.8 "
        "reproduced: %s - %s"
        % (
            hp_values,
            hp_ok,
            base,
            worst,
            best,
            best,
            berserker_survives,
            lancer_worst_floor,
            lancers_die,
            lancer_worst_exact,
            published_ok,
            "PASS" if ok else "DIVERGENCE",
        )
    )
    detail = {
        "wave3_hp": hp_values,
        "np1_multiplier": np1,
        "class_mod_rider_vs_berserker": class_mod,
        "base": round(base, 4),
        "worst_buffed": round(worst, 2),
        "best_buffed": round(best, 2),
        "berserker_hp": expected["berserker_hp"],
        "berserker_survives_at_np1_best": berserker_survives,
        "lancer_hp": expected["lancer_hp"],
        "lancer_worst_exact_class": round(lancer_worst_exact, 2),
        "lancer_worst_floor_0_5x": round(lancer_worst_floor, 2),
        "lancers_die_in_every_modelled_case": lancers_die,
        "published_best": expected["published_best"],
        "published_worst": expected["published_worst"],
        "published_reproduced": published_ok,
    }
    return _result("V5", "PASS" if ok else "FAIL", arithmetic, detail)


# ---------------------------------------------------------------------------
# V6 - X-G repeatability and HP
# ---------------------------------------------------------------------------
def check_v6(atlas):
    expected = GATE_CONSTANTS["v6"]
    quest = atlas.quest(expected["quest_id"], 1)
    stages = atlas.quest_stages(expected["quest_id"], 1)
    enemies = [enemy for stage in stages for enemy in stage.get("enemies", [])]
    after_clear = quest.get("afterClear")
    ok = (
        after_clear == expected["after_clear"]
        and len(stages) == expected["waves"]
        and len(enemies) == 1
        and enemies[0]["hp"] == expected["enemy_hp"]
    )
    arithmetic = (
        "frozen quest %s: afterClear=%r (not repeatable), stages=%d, enemies=%d, "
        "hp=%s == %s -> %s"
        % (
            expected["quest_id"],
            after_clear,
            len(stages),
            len(enemies),
            [enemy["hp"] for enemy in enemies],
            expected["enemy_hp"],
            "MATCH" if ok else "DIVERGENCE",
        )
    )
    return _result("V6", "PASS" if ok else "FAIL", arithmetic, {"afterClear": after_clear, "waves": len(stages)})


# ---------------------------------------------------------------------------
# V7 - determinism
# ---------------------------------------------------------------------------
def _holmes_source_files():
    package_dir = os.path.dirname(os.path.abspath(__file__))
    return sorted(
        os.path.join(package_dir, name)
        for name in os.listdir(package_dir)
        if name.endswith(".py")
    )


def _imports_in(path):
    with open(path, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".")[0])
    return modules


def check_v7(config_path):
    expected = GATE_CONSTANTS["v7"]
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    outputs = []
    for _ in range(expected["runs"]):
        proc = subprocess.run(
            [sys.executable, "-m", "holmes.cli", "run", "--config", config_path],
            cwd=repo_root,
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            return _result(
                "V7",
                "FAIL",
                "holmes.cli run exited %d: %s" % (proc.returncode, proc.stderr.decode("utf-8", "replace")[:400]),
            )
        outputs.append(proc.stdout)
    identical = outputs[0] == outputs[1]
    hashes = [_sha256_text(output.decode("utf-8")) for output in outputs]
    rng_violations = []
    for path in _holmes_source_files():
        bad = sorted(set(_imports_in(path)) & set(expected["forbidden_imports"]))
        if bad:
            rng_violations.append("%s imports %s" % (os.path.basename(path), bad))
    ok = identical and not rng_violations
    arithmetic = (
        "%d separate CLI runs, output SHA-256 %s vs %s -> %s; no RNG/time imports "
        "in the package -> %s"
        % (
            expected["runs"],
            hashes[0],
            hashes[1] if len(hashes) > 1 else "",
            "BYTE-IDENTICAL" if identical else "DIVERGENCE",
            "CLEAN" if not rng_violations else "VIOLATION: " + "; ".join(rng_violations),
        )
    )
    return _result("V7", "PASS" if ok else "FAIL", arithmetic, {"output_sha256": hashes})


# ---------------------------------------------------------------------------
# V8 - hard-limit integrity
# ---------------------------------------------------------------------------
def check_v8():
    expected = GATE_CONSTANTS["v8"]
    probes = run_all_probes()
    problems = []
    for probe in probes:
        if probe["verdict"] not in expected["allowed_verdicts"]:
            problems.append("%s: verdict %r not allowed" % (probe["limit"], probe["verdict"]))
        if probe["value"] is not None:
            problems.append("%s: returned a value %r" % (probe["limit"], probe["value"]))
    ok = len(probes) == expected["probes"] and not problems
    summary = ", ".join("%s=%s" % (probe["limit"], probe["verdict"]) for probe in probes)
    arithmetic = (
        "8 probes, one per hard limit: %s; every verdict UNKNOWN or FAIL and every "
        "value None -> %s"
        % (summary, "PASS" if ok else "DIVERGENCE: " + "; ".join(problems))
    )
    return _result("V8", "PASS" if ok else "FAIL", arithmetic, {"probes": probes})


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
CHECKS = ("V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8")


def run_gate(atlas, config_path):
    """Run V1..V8 in order. Any FAIL means STOP for the whole gate."""
    results = [
        check_v1(atlas),
        check_v2(atlas),
        check_v3(atlas),
        check_v4(atlas),
        check_v5(atlas),
        check_v6(atlas),
        check_v7(config_path),
        check_v8(),
    ]
    overall = "PASS" if all(row["verdict"] == "PASS" for row in results) else "FAIL"
    return {
        "gate": "V1-V8 (team-comp spec section 6.2)",
        "gate_version": GATE_VERSION,
        "constants_sha256": gate_constants_sha256(),
        "overall": overall,
        "stop": overall != "PASS",
        "results": results,
    }
