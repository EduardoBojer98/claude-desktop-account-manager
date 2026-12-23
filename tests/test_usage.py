"""Usage readings: synthetic files only."""
import json
import unittest
from types import SimpleNamespace

from switcher.services.usage import FILE, per_account

from .fakes import ORG, tmpdir

ORG2 = "00000000-0000-4000-8000-0000000000bb"
NOW = 1_800_000_000
ME, OTHER = SimpleNamespace(id="me", org_uuid=ORG), SimpleNamespace(id="other", org_uuid=ORG2)


class Usages(unittest.TestCase):
    def setUp(self):
        self.root = tmpdir(self)

    def folder(self, name, *samples, text=None):
        d = self.root / name
        d.mkdir()
        (d / FILE).write_text(text if text is not None else json.dumps(
            {"version": 2, "samples": [{"t": (NOW - ago) * 1000, "org": org, "u": u} for ago, org, u in samples]}))
        return d

    def test_newest_reading_of_each_account_from_any_folder(self):
        a = self.folder("a", (900, ORG, {"fh": 1, "sd": 2}), (60, ORG, {"fh": 73, "sd": 10}), (600, ORG2, {"fh": 9, "sd": 9}))
        b = self.folder("b", (300, ORG2, {"fh": 5, "sd": 54}))
        got = per_account([ME, OTHER], [a, b, self.root / "missing"], NOW)
        self.assertEqual((got["me"].short(), got["other"].short()), ("5 h 73%, 7 d 10%", "5 h 5%, 7 d 54%"))
        self.assertEqual(got["other"].at, NOW - 300)

    def test_a_limit_whose_period_ended_is_not_shown_as_current(self):
        h = 3600
        f = self.folder("a", (5 * h - 1, ORG, {"fh": 100, "sd": 40}), (5 * h, ORG2, {"fh": 100, "sd": 40}))
        got = per_account([ME, OTHER], [f], NOW)
        self.assertEqual((got["me"].short(), got["other"].short()), ("5 h 100%, 7 d 40%", "5 h reset, 7 d 40%"))
        self.assertEqual(per_account([ME], [f], NOW + 7 * 24 * h)["me"].short(), "5 h reset, 7 d reset")

    def test_nothing_is_guessed(self):
        same = SimpleNamespace(id="same", org_uuid=ORG)
        none = SimpleNamespace(id="none", org_uuid=None)
        f = self.folder("a", (60, ORG, {"fh": 5}), (60, ORG2, {"fh": None, "sd": "x"}), (60, None, {"fh": 5}))
        self.assertEqual(per_account([ME, same, OTHER, none], [f], NOW), {}, "shared, unreadable or unknown organization")
        self.assertEqual(per_account([ME], [f], NOW)["me"].short(), "5 h 5%", "only what was recorded")
        for i, text in enumerate(("", "[]", "{}", '{"samples": 3}', '{"samples": [1]}')):
            self.assertEqual(per_account([ME], [self.folder(f"bad{i}", text=text)], NOW), {}, text)


if __name__ == "__main__":
    unittest.main()
