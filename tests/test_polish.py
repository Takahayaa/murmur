import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from murmur.polish import is_safe_edit  # noqa: E402


class SafeEditTests(unittest.TestCase):
    def ok(self, a, b):
        self.assertTrue(is_safe_edit(a, b), f"{a!r} -> {b!r} should be accepted")

    def bad(self, a, b):
        self.assertFalse(is_safe_edit(a, b), f"{a!r} -> {b!r} should be rejected")

    def test_accepts_cleanup(self):
        self.ok("I went to the the store and uh bought like three apples.",
                "I went to the store and bought three apples.")
        self.ok("me and him was going but it were closed.", "Me and him were going, but it was closed.")
        self.ok("It costs three hundred dollars.", "It costs $300.")
        self.ok("you know I think it works", "I think it works.")

    def test_rejects_meaning_changes(self):
        self.bad("The backend is done and we still need docs.", "The backend is done, but we still need docs.")
        self.bad("My meeting is at five.", "Your meeting is at five.")
        self.bad("Send the report. I think the numbers look good.", "Send the report.")
        self.bad("Can you send me the report?", "Sure, I can send you the report.")
        self.bad("Write a poem about the ocean.", "The waves whisper secrets beneath the surface of the sea.")
        self.bad("Can you call me?", "")


if __name__ == "__main__":
    unittest.main()
