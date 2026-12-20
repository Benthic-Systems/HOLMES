"""Roster validation tests: malformed entries and ambiguous labels.

A roster is an input like the config: a malformed record must produce a clear
error instead of a KeyError, and a duplicated label must never silently
resolve to the last servant with that label. Synthetic only - these tests use
a minimal Atlas stand-in and need no frozen snapshot.
"""

import json
import os
import tempfile
import unittest

from holmes.errors import InputError
from holmes.model import ServantSlot
from holmes.roster import load_roster, party_by_labels


class _FakeAtlas:
    """Minimal Atlas stand-in for the NiceServant fields load_roster joins."""

    def servant(self, svt_id):
        return {"cards": [2, 1, 1, 2, 1], "className": "rider", "attribute": "sky"}


class RosterFileTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.atlas = _FakeAtlas()

    def _write(self, payload):
        path = os.path.join(self._tmp.name, "roster.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        return path

    def _base(self):
        return {
            "account_id_recorded": False,
            "servants": [
                {"label": "A", "svt_id": 403700, "atk_displayed": 1, "hp_displayed": 2},
            ],
        }

    def test_valid_roster_loads(self):
        slots = load_roster(self._write(self._base()), self.atlas)
        self.assertEqual([slot.label for slot in slots], ["A"])
        self.assertEqual(slots[0].atk_displayed, 1)
        self.assertEqual(slots[0].hp_displayed, 2)

    def test_missing_integer_field_is_named(self):
        payload = self._base()
        del payload["servants"][0]["atk_displayed"]
        with self.assertRaises(ValueError) as caught:
            load_roster(self._write(payload), self.atlas)
        self.assertIn("atk_displayed", str(caught.exception))

    def test_non_integer_field_is_refused(self):
        payload = self._base()
        payload["servants"][0]["hp_displayed"] = "lots"
        with self.assertRaises(ValueError) as caught:
            load_roster(self._write(payload), self.atlas)
        self.assertIn("hp_displayed", str(caught.exception))

    def test_non_object_record_is_refused(self):
        payload = self._base()
        payload["servants"] = ["not-a-record"]
        with self.assertRaises(ValueError) as caught:
            load_roster(self._write(payload), self.atlas)
        self.assertIn("servant 0", str(caught.exception))

    def test_empty_servants_is_refused(self):
        payload = self._base()
        payload["servants"] = []
        with self.assertRaises(ValueError):
            load_roster(self._write(payload), self.atlas)

    def test_fractional_number_is_refused_not_truncated(self):
        payload = self._base()
        payload["servants"][0]["atk_displayed"] = 1.5
        with self.assertRaises(ValueError) as caught:
            load_roster(self._write(payload), self.atlas)
        self.assertIn("atk_displayed", str(caught.exception))

    def test_non_finite_number_is_refused(self):
        for value in (float("inf"), float("-inf"), float("nan")):
            payload = self._base()
            payload["servants"][0]["hp_displayed"] = value
            with self.assertRaises(ValueError) as caught:
                load_roster(self._write(payload), self.atlas)
            self.assertIn("hp_displayed", str(caught.exception))

    def test_roster_errors_use_the_dedicated_input_error(self):
        payload = self._base()
        del payload["servants"][0]["svt_id"]
        with self.assertRaises(InputError):
            load_roster(self._write(payload), self.atlas)

    def test_integral_float_is_still_accepted(self):
        payload = self._base()
        payload["servants"][0]["atk_displayed"] = 5.0
        slots = load_roster(self._write(payload), self.atlas)
        self.assertEqual(slots[0].atk_displayed, 5)

    def test_non_object_root_is_refused(self):
        with self.assertRaises(ValueError) as caught:
            load_roster(self._write([]), self.atlas)
        self.assertIn("JSON object", str(caught.exception))

    def test_duplicate_labels_from_file_are_refused_at_resolution(self):
        payload = self._base()
        payload["servants"].append(dict(payload["servants"][0], atk_displayed=3))
        slots = load_roster(self._write(payload), self.atlas)
        self.assertEqual(len(slots), 2)
        with self.assertRaises(ValueError) as caught:
            party_by_labels(slots, ["A", "A", "A"])
        self.assertIn("duplicate roster label", str(caught.exception))


class PartyLabelResolutionTest(unittest.TestCase):
    def _slot(self, label, svt_id):
        return ServantSlot(
            label=label,
            svt_id=svt_id,
            atk_displayed=1,
            hp_displayed=1,
            class_name="rider",
            attribute="sky",
            cards=("arts",) * 5,
        )

    def test_duplicate_label_is_refused_not_silently_resolved(self):
        roster = [
            self._slot("Nemo", 403700),
            self._slot("Nemo", 405300),
            self._slot("Other", 105900),
        ]
        with self.assertRaises(ValueError) as caught:
            party_by_labels(roster, ["Nemo", "Other", "Nemo"])
        self.assertIn("duplicate roster label", str(caught.exception))

    def test_missing_label_is_a_clear_value_error(self):
        roster = [
            self._slot("A", 403700),
            self._slot("B", 105900),
            self._slot("C", 405300),
        ]
        with self.assertRaises(ValueError) as caught:
            party_by_labels(roster, ["A", "B", "Missing"])
        self.assertIn("no servant labelled", str(caught.exception))

    def test_unique_labels_resolve_in_declared_order(self):
        roster = [
            self._slot("Nemo", 403700),
            self._slot("Other", 105900),
            self._slot("Third", 405300),
        ]
        party = party_by_labels(roster, ["Third", "Nemo", "Other"])
        self.assertEqual([slot.svt_id for slot in party], [405300, 403700, 105900])


if __name__ == "__main__":
    unittest.main()
