import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from murmur.formatter import format_text  # noqa: E402


class FormatterTests(unittest.TestCase):
    def test_fillers_and_capitalization(self):
        self.assertEqual(format_text("um so i think uh we should go"),
                         "So I think we should go.")

    def test_stutter_repeat(self):
        self.assertEqual(format_text("I I want the the report"), "I want the report.")

    def test_scratch_that(self):
        self.assertEqual(format_text("Meet at 5. Scratch that. Meet at 6."), "Meet at 6.")

    def test_spoken_punctuation(self):
        self.assertEqual(format_text("are you coming question mark"), "Are you coming?")
        self.assertEqual(format_text("hello comma world full stop"), "Hello, world.")
        # Whisper often adds its own mark after the spoken command.
        self.assertEqual(format_text("Are you coming question mark?"), "Are you coming?")

    def test_trial_period_is_kept_mid_sentence(self):
        self.assertEqual(format_text("the trial period ends soon"), "The trial period ends soon.")

    def test_new_line_and_paragraph(self):
        self.assertEqual(format_text("Hi John. New paragraph. Thanks for the update."),
                         "Hi John.\n\nThanks for the update.")
        self.assertEqual(format_text("line one new line line two"), "Line one.\nLine two.")

    def test_bullet_commands(self):
        out = format_text("My tasks are bullet point buy milk bullet point call mom")
        self.assertEqual(out, "My tasks are:\n• Buy milk\n• Call mom")

    def test_scratch_that_in_bullets(self):
        out = format_text("update bullet point API is done bullet point tests pass scratch that tests are running")
        self.assertEqual(out, "Update:\n• API is done\n• Tests are running")

    def test_auto_numbered_list(self):
        out = format_text("I need three things. First, buy milk. Second, call mom. Finally, send the report.")
        self.assertEqual(out, "I need three things:\n1. Buy milk.\n2. Call mom.\n3. Send the report.")

    def test_no_false_list(self):
        s = "One day I went home. It was late."
        self.assertEqual(format_text(s), s)

    def test_empty(self):
        self.assertEqual(format_text("  um  "), "")

    def test_decimal_kept(self):
        self.assertEqual(format_text("it costs 3.5 dollars"), "It costs 3.5 dollars.")


class NewFeatureTests(unittest.TestCase):
    def test_backtrack(self):
        self.assertEqual(format_text("Send it by Thursday, no wait, Friday."), "Send it by Friday.")
        self.assertEqual(format_text("Meet at 5 pm, no wait, 6 pm."), "Meet at 6 pm.")

    def test_code_casing(self):
        self.assertEqual(format_text("Rename it to camel case user name."), "Rename it to userName.")
        self.assertEqual(format_text("snake case max retry count"), "max_retry_count")

    def test_snippets(self):
        cfg = {"snippets": {"my email": "me@example.com"}}
        self.assertEqual(format_text("My email.", cfg), "me@example.com")
        self.assertEqual(format_text("Send it to my email.", cfg), "Send it to me@example.com.")

    def test_tones(self):
        cfg = {"tones": {"personal": "very_casual", "work": "casual"}, "vocabulary": ["Priya"]}
        self.assertEqual(format_text("Hey Priya, are you coming? I'll bring snacks.", cfg, "personal"),
                         "hey Priya, are you coming? i'll bring snacks")
        self.assertEqual(format_text("Sounds good, I'll push the fix.", cfg, "work"),
                         "Sounds good, I'll push the fix")
        self.assertEqual(format_text("I don't think so. Don't you think?", {"tones": {"other": "formal"}}),
                         "I do not think so. Don't you think?")

    def test_email_layout(self):
        out = format_text("Hi John, thanks for the update. Best regards, Sam.", {}, "email")
        self.assertEqual(out, "Hi John,\n\nThanks for the update.\n\nBest regards,\nSam")


class AppContextTests(unittest.TestCase):
    def test_classify(self):
        from murmur.appcontext import classify
        self.assertEqual(classify("slack.exe", "Chrome_WidgetWin_1", "general - Slack"), "work")
        self.assertEqual(classify("WhatsApp.exe", "", ""), "personal")
        self.assertEqual(classify("OUTLOOK.EXE", "rctrl_renwnd32", "Inbox"), "email")
        self.assertEqual(classify("Code.exe", "Chrome_WidgetWin_1", "main.py - Visual Studio Code"), "code")
        self.assertEqual(classify("chrome.exe", "Chrome_WidgetWin_1", "Inbox (3) - me@x.com - Gmail - Google Chrome"), "email")
        self.assertEqual(classify("msedge.exe", "", "Notes about Outlook - Notion - Microsoft Edge"), "other")
        self.assertEqual(classify("notepad.exe", "Notepad", "Untitled"), "other")


if __name__ == "__main__":
    unittest.main()
