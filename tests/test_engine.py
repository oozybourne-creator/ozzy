"""Tests for the generic command-matching engine."""

import unittest

from netsim.engine import CommandSpec, MatchOutcome, try_match


def spec(pattern):
    return CommandSpec(pattern, handler=lambda s, a: None)


class TryMatchTest(unittest.TestCase):
    def test_exact_match(self):
        m = try_match(["show", "version"], spec("show version"))
        self.assertEqual(m.kind, MatchOutcome.FULL)
        self.assertEqual(m.exact, 2)

    def test_prefix_abbreviation(self):
        m = try_match(["sh", "ver"], spec("show version"))
        self.assertEqual(m.kind, MatchOutcome.FULL)
        self.assertEqual(m.exact, 0)

    def test_case_insensitive(self):
        m = try_match(["SHOW", "Version"], spec("show version"))
        self.assertEqual(m.kind, MatchOutcome.FULL)

    def test_partial_is_incomplete(self):
        m = try_match(["show"], spec("show version"))
        self.assertEqual(m.kind, MatchOutcome.PARTIAL)

    def test_wrong_token(self):
        m = try_match(["show", "vlans"], spec("show version"))
        self.assertEqual(m.kind, MatchOutcome.NONE)
        self.assertEqual(m.progress, 1)

    def test_extra_tokens_rejected(self):
        m = try_match(["show", "version", "detail"], spec("show version"))
        self.assertEqual(m.kind, MatchOutcome.NONE)

    def test_placeholder_capture(self):
        m = try_match(["ping", "10.0.0.1"], spec("ping <target>"))
        self.assertEqual(m.kind, MatchOutcome.FULL)
        self.assertEqual(m.args["target"], "10.0.0.1")

    def test_rest_capture(self):
        m = try_match(["description", "uplink", "to", "core"],
                      spec("description <text...>"))
        self.assertEqual(m.kind, MatchOutcome.FULL)
        self.assertEqual(m.args["text"], "uplink to core")

    def test_rest_requires_one_token(self):
        m = try_match(["description"], spec("description <text...>"))
        self.assertEqual(m.kind, MatchOutcome.PARTIAL)


if __name__ == "__main__":
    unittest.main()
