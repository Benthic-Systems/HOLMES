"""SYNTHETIC-ONLY positive contract fixture generator.

This is NOT a SAINTGRAPH client and it NEVER creates a real export. It writes
a deterministic, contract-shaped bundle that the SYNTHETIC-ONLY mock adapter
(``holmes.mock_export``) accepts, for offline tests only.

Every value is explicitly synthetic:

* manifest ``synthetic: true``, ``real_export: false``,
  ``account_id_recorded: false``, and NO ``verified`` claim is made;
* the manifest ``identity_gate`` A1-A6 ``PASS`` values are MOCK-CONTRACT
  FIXTURE DATA ONLY: they exist to exercise the mock adapter's accept path.
  They are NOT a real gate pass, NOT verification of any export, NOT an
  integration, and they do NOT unblock Phase 2;
* servant IDs are SYNTHETIC SENTINELS (9000001, 9000002) with
  ``SYNTHETIC-*`` labels - they are not FGO IDs and are not derived from any
  real servant;
- every hash is the SHA-256 of the synthetic content that produced it;
* ``source.captured_at`` is the literal marker ``SYNTHETIC``, not a time;
* blocked fields stay null with status U; equip records are all-U
  placeholders because CE handling remains blocked.

Same seed -> same bytes. Phase 2 remains BLOCKED.
"""

import hashlib
import json
import os

from holmes.mock_export import REQUIRED_GATES, SCHEMA_VERSION

SEED = "holmes-synthetic-v1"

# MOCK-CONTRACT FIXTURE DATA ONLY: never a real gate pass or verification.
MOCK_CONTRACT_FIXTURE_NOTE = (
    "SYNTHETIC fixture: identity_gate A1-A6 PASS values exercise the mock "
    "adapter accept path only; not a real gate pass, not verification, not "
    "integration, and no Phase 2 unblock"
)

SYNTHETIC_SERVANTS = (
    {
        "synthetic_label": "SYNTHETIC-SERVANT-A",
        "atlas_id": 9000001,
        "collection_no": 9001,
        "class_name": "rider",
        "rarity": 5,
        "attribute": "sky",
        "cards": ["arts", "arts", "buster", "quick", "quick"],
        "level": 90,
        "skill_levels": [10, 10, 10],
    },
    {
        "synthetic_label": "SYNTHETIC-SERVANT-B",
        "atlas_id": 9000002,
        "collection_no": 9002,
        "class_name": "saber",
        "rarity": 4,
        "attribute": "star",
        "cards": ["arts", "buster", "buster", "quick", "quick"],
        "level": 80,
        "skill_levels": [6, 6, 6],
    },
)

U_FIELDS = ("np_level", "fou_atk", "fou_hp", "atk_displayed", "hp_displayed", "bond")
EQUIP_FIELDS = ("atlas_id", "level", "mlb", "atk", "hp", "effect", "equipped_by")


def _sha256(data):
    return hashlib.sha256(data).hexdigest().upper()


def _jsonl(records):
    return b"".join(
        (json.dumps(record, sort_keys=True) + "\n").encode("utf-8") for record in records
    )


def _servant_record(spec, seed):
    record = {
        "synthetic": True,
        "synthetic_label": spec["synthetic_label"],
        "atlas_id": spec["atlas_id"],
        "collection_no": spec["collection_no"],
        "class_name": spec["class_name"],
        "rarity": spec["rarity"],
        "attribute": spec["attribute"],
        "cards": list(spec["cards"]),
        "level": spec["level"],
        "skill_levels": list(spec["skill_levels"]),
        "source": {
            "screenshot_sha256": _sha256(
                ("SYNTHETIC screenshot %s %s" % (seed, spec["synthetic_label"])).encode("utf-8")
            ),
            "captured_at": "SYNTHETIC",
        },
        "field_status": {
            "atlas_id": "D",
            "collection_no": "D",
            "class_name": "D",
            "rarity": "D",
            "attribute": "D",
            "cards": "D",
            "level": "R",
            "skill_levels": "R",
        },
    }
    for field in U_FIELDS:
        record[field] = None
        record["field_status"][field] = "U"
    return record


def _equip_placeholder(label):
    return {
        "synthetic": True,
        "synthetic_label": label,
        "atlas_id": None,
        "level": None,
        "mlb": None,
        "atk": None,
        "hp": None,
        "effect": None,
        "equipped_by": None,
        "field_status": {field: "U" for field in EQUIP_FIELDS},
    }


def build_bundle(root, seed=SEED):
    """Write the deterministic synthetic bundle under ``root``.

    Returns a summary of the content hashes (no real identity is recorded).
    """
    os.makedirs(root, exist_ok=True)
    servants = [_servant_record(spec, seed) for spec in SYNTHETIC_SERVANTS]
    equips = [_equip_placeholder("SYNTHETIC-EQUIP-A")]
    servants_bytes = _jsonl(servants)
    equips_bytes = _jsonl(equips)
    gate_bytes = ("SYNTHETIC gate report: A1-A6 PASS (%s)\n" % seed).encode("utf-8")

    paths = {
        "servants.jsonl": servants_bytes,
        "equips.jsonl": equips_bytes,
        "gate-report.txt": gate_bytes,
    }
    for name, data in paths.items():
        with open(os.path.join(root, name), "wb") as fh:
            fh.write(data)

    manifest = {
        "synthetic": True,
        "real_export": False,
        "fixture_note": MOCK_CONTRACT_FIXTURE_NOTE,
        "schema_version": SCHEMA_VERSION,
        "run_id": "SYNTHETIC-%s" % seed,
        "account_id_recorded": False,
        "guest": {
            "fingerprint": "SYNTHETIC/fingerprint",
            "kernel": "SYNTHETIC/kernel",
            "display": "SYNTHETIC/display",
        },
        "fgo_version": {"version_name": "SYNTHETIC", "version_code": 0},
        "atlas_snapshot": {"snapshot_hash": "SYNTHETIC", "data_ver": 0},
        "identity_gate": {
            "report_path": "gate-report.txt",
            "report_sha256": _sha256(gate_bytes),
            "constants_sha256": _sha256(b"SYNTHETIC gate constants"),
            # MOCK-CONTRACT FIXTURE DATA ONLY - see MOCK_CONTRACT_FIXTURE_NOTE.
            "verdicts": {gate: "PASS" for gate in REQUIRED_GATES},
        },
        "owner_waiver": None,
        "files": [
            {"path": name, "bytes": len(data), "sha256": _sha256(data)}
            for name, data in paths.items()
        ],
        "parked": [],
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with open(os.path.join(root, "manifest.json"), "wb") as fh:
        fh.write(manifest_bytes)

    return {
        "seed": seed,
        "servant_count": len(servants),
        "equip_count": len(equips),
        "manifest_sha256": _sha256(manifest_bytes),
        "servants_sha256": _sha256(servants_bytes),
        "equips_sha256": _sha256(equips_bytes),
        "gate_report_sha256": _sha256(gate_bytes),
    }


if __name__ == "__main__":
    import sys
    import tempfile

    target = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="holmes-synthetic-bundle-")
    print(json.dumps(build_bundle(target), sort_keys=True))
