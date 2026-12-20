"""Frozen Atlas static-data access for HOLMES.

READ-ONLY: every file is opened read-only from a frozen on-disk evidence
directory and verified against a pinned SHA-256 before use. Nothing is
fetched, written or re-fetched at run time (spec section 1.3: Atlas static
data is ingested from frozen on-disk snapshots, not fetched at run time).

The pinned hashes were computed from the frozen files listed in
PINNED_INPUTS. A mismatch raises ProvenanceError; it is never silently
accepted.
"""

import hashlib
import json
import os

# Class names used by NiceClassRelation / NiceClassAttackRate keys.
KNOWN_CLASSES = (
    "saber",
    "archer",
    "lancer",
    "rider",
    "caster",
    "assassin",
    "berserker",
    "shielder",
    "ruler",
    "alterEgo",
    "avenger",
    "moonCancer",
    "foreigner",
    "pretender",
    "beast",
)

KNOWN_ATTRIBUTES = ("human", "sky", "earth", "star", "beast")


class ProvenanceError(Exception):
    """A frozen input file is missing or its hash does not match the pin."""


class MissingStaticField(Exception):
    """A required static field is absent from the frozen snapshot."""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


# Pinned SHA-256 (uppercase hex) for every frozen file HOLMES reads.
# Recorded 2026-12-16 from the on-disk frozen evidence dirs; the same Atlas
# JSON files are byte-identical across the frozen dirs they appear in.
PINNED_INPUTS = {
    # Atlas constants (frozen evidence class-system-20261216T080159Z; the
    # copies in damage-model-20261216T074545Z are byte-identical).
    "NiceClassRelation.json": "951EF2E93E6E612AA18C6AB24F2CD1D6C4D6DFBE819C780800330FEB775074E4",
    "NiceCard.json": "8D9EDFF2B0931240B0543ABC446B39D2364ED37242D31D62D6FB8571874D79A4",
    "NiceConstant.json": "A4FE18EAC55AE85D41F664DB0C2A24DED7B5E32C348083FA01E9BC837418F19E",
    "NiceAttributeRelation.json": "6624F75D4EF52D194BD2B1893ADF62C5DEA939E53E81FD5D4033728E9D88D7A9",
    "NiceClassAttackRate.json": "E9B988E6B90FF448FB8D82E81244E0973204171CAEF9440B77EA9898FD34066C",
    # Locked-party servant records (frontline-np-20261216T084101Z/servant-nice).
    "nice-JP-servant-403700_nemo-base.json": "69233A6123D1AED9397D1DCFC8AEFE96679E388F3EC1E157510B949502DD15B6",
    "nice-JP-servant-405300_nemo-santa.json": "88AF1C989373A9ECB832B14C3142B8A30ABEE625482C7138D4EDDBA6C87E4DCA",
    "nice-JP-servant-405700_nemo-noah.json": "3C7D3F86B8430826076E86634E5A2AE25881548DAD70E38F7B94A6F134215A62",
    "nice-JP-servant-105900_yamato-takeru.json": "BFE0E983100267129C9DAB83D43A8BAC39234AF8D21837EF1574F38A37C45868",
    # Quest phases (atlas-lookup-20261216T065917Z).
    "jp-quest-93000002-phase1-nice.json": "95E950303DA59C85A334A353FB74D518D9F4D5BEF243665ED6D358BB57743E13",
    "jp-quest-93000009-phase1-nice.json": "6B6316CA445BB25A84983A3485EC91932B44B1697E5196DD0D2948AA2412B1BF",
    "jp-quest-93000201-phase1-nice.json": "1A6D4EA452FAEAD2F889CAC65F8B5FC7036CF20C1E433A33A7226F1479B0B195",
    # CE starting-gauge table (craft-essence-20261216T083126Z).
    "ce-starting-np.csv": "EEEF146901AA2987D31181ABF856A35ADE5C0DC9E363131B6C7DF975AF15411F",
    # Machine-readable mechanics facts (fgo-mechanics-reference-20261216T045442Z).
    "facts.tsv": "FDB47BA97CE9C71E068D5BAAB50BBA04FC2B4E01D17282BE4E3D17604D8CF3DD",
}


class FrozenFile:
    """One verified frozen input file.

    The file is read exactly ONCE: the buffer that is hashed is the buffer
    served by read_bytes/read_text/read_json, so a file changed on disk
    between verification and use can never be consumed.
    """

    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)
        with open(path, "rb") as fh:
            data = fh.read()
        self._data = data
        self.size = len(data)
        self.sha256 = hashlib.sha256(data).hexdigest().upper()
        pinned = PINNED_INPUTS.get(self.name)
        if pinned is None:
            raise ProvenanceError(
                "no pinned hash for %s; refusing to use unpinned input" % self.name
            )
        if self.sha256 != pinned:
            raise ProvenanceError(
                "hash mismatch for %s: on disk %s, pinned %s"
                % (path, self.sha256, pinned)
            )

    def read_bytes(self):
        """The exact bytes that passed SHA-256 verification."""
        return self._data

    def read_json(self):
        return json.loads(self.read_bytes().decode("utf-8"))

    def read_text(self):
        return self.read_bytes().decode("utf-8")

    def as_input_row(self, role):
        return {
            "role": role,
            "path": self.path,
            "bytes": self.size,
            "sha256": self.sha256,
            "pinned": PINNED_INPUTS.get(self.name),
        }


def _pinned_path(directory, name):
    path = os.path.join(directory, name)
    if not os.path.exists(path):
        raise ProvenanceError("frozen input missing: %s" % path)
    return path


def servant_file_name(svt_id):
    """Frozen servant file name for a svtId, or raise."""
    mapping = {
        403700: "nice-JP-servant-403700_nemo-base.json",
        405300: "nice-JP-servant-405300_nemo-santa.json",
        405700: "nice-JP-servant-405700_nemo-noah.json",
        105900: "nice-JP-servant-105900_yamato-takeru.json",
    }
    if svt_id not in mapping:
        raise MissingStaticField(
            "no frozen NiceServant file is pinned for svtId %s; it stays UNKNOWN" % svt_id
        )
    return mapping[svt_id]


def quest_file_name(quest_id, phase=1):
    mapping = {
        93000002: "jp-quest-93000002-phase1-nice.json",
        93000009: "jp-quest-93000009-phase1-nice.json",
        93000201: "jp-quest-93000201-phase1-nice.json",
    }
    if phase != 1 or quest_id not in mapping:
        raise MissingStaticField(
            "no frozen NiceQuest file is pinned for quest %s phase %s; it stays UNKNOWN"
            % (quest_id, phase)
        )
    return mapping[quest_id]


class AtlasSnapshot:
    """Read-only accessor over one frozen Atlas snapshot.

    Every file is hash-verified against PINNED_INPUTS on first use and
    cached for the lifetime of the object.
    """

    def __init__(self, constants_dir, servant_dir, quest_dir, ce_dir, facts_tsv):
        self.constants_dir = constants_dir
        self.servant_dir = servant_dir
        self.quest_dir = quest_dir
        self.ce_dir = ce_dir
        self.facts_tsv = facts_tsv
        self._cache = {}
        self._files = {}

    # -- generic loading -------------------------------------------------
    def file(self, directory, name):
        key = (directory, name)
        if key not in self._files:
            self._files[key] = FrozenFile(_pinned_path(directory, name))
        return self._files[key]

    def _json(self, directory, name):
        key = (directory, name)
        if key not in self._cache:
            self._cache[key] = self.file(directory, name).read_json()
        return self._cache[key]

    def inputs(self):
        """Every frozen file used so far, for the evidence record."""
        return [f for f in self._files.values()]

    # -- Atlas constants -------------------------------------------------
    def class_relation(self, attacker, defender):
        """NiceClassRelation[attacker][defender] in per-mille."""
        table = self._json(self.constants_dir, "NiceClassRelation.json")
        if attacker not in table or defender not in table.get(attacker, {}):
            raise MissingStaticField(
                "no class relation for %s vs %s in the frozen snapshot"
                % (attacker, defender)
            )
        return table[attacker][defender]

    def class_attack_rate(self, class_name):
        table = self._json(self.constants_dir, "NiceClassAttackRate.json")
        if class_name not in table:
            raise MissingStaticField("no class attack rate for %s" % class_name)
        return table[class_name]

    def attribute_relation(self, attacker, defender):
        table = self._json(self.constants_dir, "NiceAttributeRelation.json")
        if attacker not in table or defender not in table.get(attacker, {}):
            raise MissingStaticField(
                "no attribute relation for %s vs %s in the frozen snapshot"
                % (attacker, defender)
            )
        return table[attacker][defender]

    def card(self, card_type, position):
        """NiceCard[type][position] (adjustAtk / addAtk / ... per-mille)."""
        table = self._json(self.constants_dir, "NiceCard.json")
        key = {"arts": "1", "buster": "2", "quick": "3"}[card_type]
        entry = table.get(key, {}).get(str(position))
        if entry is None:
            raise MissingStaticField(
                "no NiceCard entry for %s position %s" % (card_type, position)
            )
        return entry

    def constant(self, name):
        table = self._json(self.constants_dir, "NiceConstant.json")
        if name not in table:
            raise MissingStaticField("no NiceConstant %s" % name)
        return table[name]

    # -- Servants / quests / CE ------------------------------------------
    def servant(self, svt_id):
        return self._json(self.servant_dir, servant_file_name(svt_id))

    def quest(self, quest_id, phase=1):
        return self._json(self.quest_dir, quest_file_name(quest_id, phase))

    def quest_stages(self, quest_id, phase=1):
        quest = self.quest(quest_id, phase)
        stages = quest.get("stages")
        if not stages:
            raise MissingStaticField("quest %s has no stages in the frozen snapshot" % quest_id)
        return stages

    def ce_starting_np_rows(self):
        """Rows of ce-starting-np.csv, each a dict with base_pct / mlb_pct."""
        import csv
        import io

        text = self.file(self.ce_dir, "ce-starting-np.csv").read_text()
        return list(csv.DictReader(io.StringIO(text)))

    def facts(self):
        """facts.tsv rows as dicts (id, section, fact, value, ...)."""
        text = self.file(os.path.dirname(self.facts_tsv), "facts.tsv").read_text()
        rows = []
        lines = text.splitlines()
        header = lines[0].split("\t")
        for line in lines[1:]:
            if not line.strip():
                continue
            parts = line.split("\t")
            rows.append(dict(zip(header, parts)))
        return rows

    def fact_value(self, fact_id):
        for row in self.facts():
            if row.get("id") == fact_id:
                return row.get("value")
        return None
