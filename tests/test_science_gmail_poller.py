"""Offline tests. All Gmail calls and home-directory state are isolated."""
import base64
import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import call, patch

from tools import science_gmail_poller as poller


HUMAN = {"from": "A. Author <author@example.org>", "subject": "Re: Audit"}


class ClassificationTests(unittest.TestCase):
    def test_reply_language(self):
        cases = {
            "CONFIRMED": [
                "I confirm that our analysis contains a bug.",
                "You are right, there was an error in Table 2.",
                "We acknowledge the typo and will check other rows.",
                "We will issue a correction.",
                "We are preparing an erratum.",
                "We've retracted the paper.",
                "The journal has published a retraction.",
                "We found an error in the analysis.",
            ],
            "INVESTIGATING": [
                "I'm checking with my co-authors.",
                "I’ll check with the team.",
                "Please give us a few more days.",
                "We need more time to review the records.",
                "We will look into this and get back to you.",
                "We will check and confirm the error.",
                "We are investigating whether there was an error.",
            ],
            "CLARIFICATION_OR_DISPUTE": [
                "We found no error.",
                "We cannot confirm the bug.",
                "I don't agree that there was an error.",
                "Can you confirm the error?",
                "We confirm that the standard error was calculated correctly.",
                "If there was a bug, we would issue a correction.",
                "The discrepancy reflects rounding.",
                "This is correct as published.",
                "I spoke to Elson.\n> We confirm the error.",
                "Thanks.\nOn Monday, A. Author wrote:\nWe will issue a correction.",
                "Thanks.<blockquote>We have submitted a correction.</blockquote>",
                "Thanks.\n-----Original Message-----\nThere was a bug.",
            ],
            "PERSONAL_URGENT": ["Please call me now.", "Family emergency, please respond ASAP."],
        }
        for expected, examples in cases.items():
            for body in examples:
                with self.subTest(body=body):
                    self.assertEqual(poller.classify(HUMAN["from"], "Re: Error confirmed",
                                                     poller.reply_text(body)), expected)

    def test_expert_only_from_sender(self):
        for name in ("Fanelli", "Bik", "Oransky", "Nuijten", "Elson", "Carlisle", "Ioannidis"):
            with self.subTest(name=name):
                self.assertEqual(poller.classify(f"Dr. {name} <reader@example.org>", "", "We found a bug."),
                                 "EXPERT_FEEDBACK")
        self.assertEqual(poller.classify("elson@example.org", "", "Thanks"), "EXPERT_FEEDBACK")
        self.assertEqual(poller.classify("Dr. Fanelli", "", "Thanks"), "EXPERT_FEEDBACK")
        self.assertEqual(poller.classify("staff@elson.example.org", "", ""), "CLARIFICATION_OR_DISPUTE")
        self.assertEqual(poller.classify("Nelson <n@example.org>", "Bik", "Fanelli"), "CLARIFICATION_OR_DISPUTE")

    def test_subject_urgent(self):
        self.assertEqual(poller.classify(HUMAN["from"], "Urgent: pick up", "Hi"), "PERSONAL_URGENT")


class PollTests(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.root = self.home / ".local/state/rstack"
        self.latest = self.root / "science_gmail_latest.md"
        self.seen = self.root / "science_gmail_seen.json"
        self.patched(patch.dict(os.environ, HOME=home.name))
        self.stdout = self.patched(patch("sys.stdout", new_callable=io.StringIO))
        self.stderr = self.patched(patch("sys.stderr", new_callable=io.StringIO))
        self.run_cli = self.patched(patch.object(subprocess, "run"))

    def patched(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def responses(self, *items):
        self.run_cli.side_effect = [
            item if isinstance(item, Exception) else subprocess.CompletedProcess([], 0, json.dumps(item).encode())
            for item in items
        ]

    def test_commands_dedup_and_new_message_in_same_thread(self):
        first = {"id": "m1", "threadId": "thread"}
        self.responses({"messages": [first, first]}, dict(HUMAN, body="We made a mistake."))
        self.assertEqual(poller.main(["--once"]), 0)
        kwargs = dict(capture_output=True, check=True, timeout=30)
        search = ["gmail", "readonly", "search", '(in:inbox OR label:"Open Science") newer_than:2d -from:me',
                  "--max", "40", "--json"]
        self.assertEqual(self.run_cli.call_args_list, [
            call(search, **kwargs), call(["gmail", "readonly", "get", "m1", "--json"], **kwargs)])
        self.assertEqual(self.latest.read_text().count("CONFIRMED"), 1)
        for path in (self.latest, self.seen):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        before = self.latest.stat().st_ino
        self.responses([first])
        self.assertEqual(poller.main(["--once"]), 0)
        self.assertEqual(self.latest.stat().st_ino, before)
        self.responses({"results": [first, {"messageId": "m2", "threadId": "thread"}]},
                       dict(HUMAN, body="Please give me a week."))
        self.assertEqual(poller.main(["--once"]), 0)
        self.assertEqual(json.loads(self.seen.read_text()), ["m1", "m2"])
        self.assertIn("INVESTIGATING", self.latest.read_text())
        self.assertNotIn("CONFIRMED", self.latest.read_text())

    def test_automated_and_self_mail_seen_without_replacing_digest(self):
        alias = self.home / ".config/rstack/audit_from_email"
        alias.parent.mkdir(parents=True)
        alias.write_text("alias@example.org\n")
        self.root.mkdir(parents=True)
        self.latest.write_text("keep this")
        ignored = [
            {"from": "Me <ALIAS@example.org>"}, {"from": "mailer-daemon@example.org"},
            {"from": "no-reply@example.org"}, {"from": "donotreply@example.org"},
            {"subject": "Out of Office"}, {"subject": "Automatic reply: Audit"},
            {"subject": "Undeliverable: paper"}, {"subject": "Delivery Status Notification (Failure)"},
            {"subject": "Your receipt from the journal"}, {"subject": "Submission received"},
            {"subject": "Receipt #47"}, {"subject": "Delivery incomplete"},
            {"headers": {"Auto-Submitted": "auto-replied"}}, {"headers": {"Precedence": "bulk"}},
            {"headers": {"List-Unsubscribe": "unsubscribe"}},
            {"body": "This is an automated response."}, {"body": "I am currently out of the office."},
        ]
        ids = [str(i) for i in range(len(ignored))]
        self.responses(ids, *(dict(HUMAN, **fields) for fields in ignored))
        self.assertEqual(poller.main(["--once"]), 0)
        self.assertEqual(self.latest.read_text(), "keep this")
        self.assertEqual(json.loads(self.seen.read_text()), sorted(ids))

    def test_dry_run_previews_without_writes(self):
        self.responses(["a"], dict(HUMAN, body="We confirm the error.\n> private quoted history"))
        self.assertEqual(poller.main(["--dry-run"]), 0)
        output = self.stdout.getvalue()
        for expected in ("CONFIRMED", "Re: Audit", "A. Author", "We confirm the error."):
            self.assertIn(expected, output)
        self.assertNotIn("private quoted history", output)
        self.assertFalse(self.root.exists())

    def test_nested_headers_and_multipart(self):
        def part(kind, text):
            data = base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")
            return {"mimeType": kind, "body": {"data": data}}

        payload = {
            "headers": [{"name": k, "value": v} for k, v in HUMAN.items()],
            "parts": [part("text/html", "We made a mistake."), part("text/plain", "I am investigating.")],
        }
        self.responses(["a", "b"], {"message": {"payload": payload}},
                       {"headers": {"From": "Bik", "Subject": "Comments"}, "body": "Thoughts"})
        self.assertEqual(poller.main(["--once", "--dry-run"]), 0)
        self.assertIn("EXPERT_FEEDBACK", self.stdout.getvalue())
        self.assertIn("INVESTIGATING", self.stdout.getvalue())
        self.assertNotIn("CONFIRMED", self.stdout.getvalue())
        self.assertFalse(self.root.exists())

    def test_partial_failure_retries_only_failed_gets(self):
        self.responses(["a", "b", "c"], subprocess.TimeoutExpired("gmail", 30),
                       {"error": "private error"}, dict(HUMAN, body="Thanks"))
        self.assertEqual(poller.main(["--once"]), 1)
        self.assertEqual(json.loads(self.seen.read_text()), ["c"])
        self.assertNotIn("private error", self.stderr.getvalue())
        self.responses(["a", "b", "c"], HUMAN, HUMAN)
        self.assertEqual(poller.main(["--once"]), 0)
        self.assertEqual(json.loads(self.seen.read_text()), ["a", "b", "c"])

    def test_failing_search_and_malformed_state(self):
        for failure in (subprocess.CalledProcessError(1, "gmail", stderr="sensitive"),
                        {"error": "sensitive"}, [{"threadId": "thread"}], ["--help"]):
            self.responses(failure)
            self.assertEqual(poller.main(["--once"]), 1)
            self.assertFalse(self.root.exists())
            self.assertNotIn("sensitive", self.stderr.getvalue())
        self.root.mkdir(parents=True)
        self.seen.write_text("bad json")
        self.assertEqual(poller.main(["--once"]), 1)
        self.assertEqual(self.seen.read_text(), "bad json")

    def test_failed_digest_write_keeps_ids_retryable(self):
        self.responses(["a"], dict(HUMAN, body="Thanks"))
        with patch.object(poller, "save", side_effect=OSError):
            self.assertEqual(poller.main(["--once"]), 1)
        self.assertFalse(self.seen.exists())

    def test_empty_search(self):
        self.responses({"resultSizeEstimate": 0})
        self.assertEqual(poller.main(["--once"]), 0)
        self.assertFalse(self.root.exists())


class LaunchAgentTests(unittest.TestCase):
    def test_agent(self):
        path = Path(__file__).resolve().parents[1] / "launchd/com.ricardo.science-gmail-poller.plist"
        job = plistlib.loads(path.read_bytes())
        self.assertEqual(job["Label"], path.stem)
        self.assertEqual(job["StartInterval"], 1800)
        self.assertEqual(job["ProgramArguments"][-2:], ["__REPO_ROOT__/tools/science_gmail_poller.py", "--once"])


if __name__ == "__main__":
    unittest.main()
