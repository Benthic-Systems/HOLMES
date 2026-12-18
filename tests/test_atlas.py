"""Frozen-input provenance tests: hash pins are enforced, never assumed.

`holmes.atlas` refuses unpinned inputs, refuses files whose bytes do not match
the pin, and declares unknown servant/quest IDs as MISSING instead of guessing.
The tamper test proves the pin is checked in both directions on a real frozen
file.
"""

import os
import shutil
import tempfile
import unittest

from holmes.atlas import (
    AtlasSnapshot,
    FrozenFile,
    MissingStaticField,
    ProvenanceError,
    quest_file_name,
    servant_file_name,
)
from tests import support

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.environ.get("HOLMES_CONFIG") or os.path.join(REPO_ROOT, "config", "example.json")


def _data_available():
    if not os.path.exists(CONFIG_PATH):
        return False
    from holmes.config import load_config, validate_config

    try:
        return not validate_config(load_config(CONFIG_PATH))
    except Exception:
        return False


class TestUnpinnedAndUnknownInputs(unittest.TestCase):
    def test_unpinned_file_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "not-a-pinned-input.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("{}")
            with self.assertRaises(ProvenanceError):
                FrozenFile(path)

    def test_missing_pinned_file_is_refused(self):
        atlas = AtlasSnapshot("no-such-dir", "no-such-dir", "no-such-dir", "no-such-dir", "no-such-dir")
        with self.assertRaises(ProvenanceError):
            atlas.file("no-such-dir", "NiceCard.json")

    def test_unknown_servant_id_is_declared_missing(self):
        with self.assertRaises(MissingStaticField):
            servant_file_name(999999)

    def test_unknown_quest_id_or_phase_is_declared_missing(self):
        with self.assertRaises(MissingStaticField):
            quest_file_name(1)
        with self.assertRaises(MissingStaticField):
            quest_file_name(93000002, phase=2)


@support.requires_frozen_data(_data_available(), "frozen Atlas snapshot not available on this host")
class TestPinnedHashEnforcement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from holmes.cli import _build_atlas
        from holmes.config import load_config

        cls.config = load_config(CONFIG_PATH)
        cls.atlas = _build_atlas(cls.config)

    def test_pinned_file_verifies_and_records_its_pin(self):
        constants_dir = self.config["frozen_data"]["atlas_constants_dir"]
        frozen = FrozenFile(os.path.join(constants_dir, "NiceCard.json"))
        row = frozen.as_input_row("test")
        self.assertEqual(row["pinned"], frozen.sha256)
        self.assertEqual(row["sha256"], frozen.sha256)
        self.assertEqual(row["bytes"], frozen.size)

    def test_tampered_copy_is_refused(self):
        constants_dir = self.config["frozen_data"]["atlas_constants_dir"]
        source = os.path.join(constants_dir, "NiceCard.json")
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "NiceCard.json")
            shutil.copyfile(source, target)
            with open(target, "r+b") as fh:
                fh.seek(0)
                fh.write(b" ")
            with self.assertRaises(ProvenanceError):
                FrozenFile(target)


if __name__ == "__main__":
    unittest.main()
