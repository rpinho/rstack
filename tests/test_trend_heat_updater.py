"""Synthetic x-hot-watch fixtures. Never read user drafts or call a provider."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import decision_client, trend_heat_updater as trend


NOW = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
GENRES = ("space", "medical", "physics", "ai_benchmark", "earth", "sports")


def post(ident, age=0, author="ExampleFeed"):
    return {
        "post_id": str(ident),
        "author": author,
        "url": f"https://x.com/{author}/status/{ident}",
        "queued_utc": (NOW - timedelta(hours=age)).isoformat().replace("+00:00", "Z"),
    }


def draft(row, text):
    quoted = "\n".join("> " + line for line in text.splitlines())
    return (f"## HOT {row['queued_utc']} @{row['author']} {row['url']}\n"
            f"Status: hot\n\n{quoted}\n\n")


def decision(**scores):
    probabilities = dict.fromkeys(GENRES, 0.0)
    probabilities.update(scores)
    return {
        "available": True, "provider": "gemini", "model": "gemini-decision-1",
        "answers": {"genre": {"type": "choice", "probabilities": probabilities}},
    }


class TrendHeatTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.hot = root / "hot.jsonl"
        self.drafts = root / "REPLY_DRAFTS.md"
        self.out = root / "state" / "trend_heat.json"
        client = patch.object(decision_client, "try_decide", autospec=True)
        self.decide = client.start()
        self.addCleanup(client.stop)

    def queue(self, *rows):
        self.hot.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def run_update(self, offline=True):
        result = trend.update_trend_heat(self.hot, self.drafts, self.out, offline=offline, now=NOW)
        self.assertEqual(json.loads(self.out.read_text()), result)
        return result

    def test_half_life_and_future_clamp(self):
        for age, weight in [(-5, 1), (0, 1), (18, 0.5 ** 0.5), (36, 0.5), (72, 0.25)]:
            with self.subTest(age=age):
                self.assertEqual(trend.decay_weight(age), weight)
                self.queue(post(1, age, "NASA"))
                result = self.run_update()
                self.assertAlmostEqual(result["genre_heat"]["space"], weight, places=6)
                self.assertEqual(result["genre_boost"]["space"], round(4 * weight, 2))

    def test_inclusive_cutoff_invalid_rows_and_duplicate_ids(self):
        self.queue(post(1, 168, "NBA"), post(2, 168.001, "NASA"),
                   post(3, 48, "CERN"), post(3, 36, "NIH"),
                   dict(post(4), queued_utc="broken"), {}, None)
        with self.hot.open("a") as stream:
            stream.write('\n{"truncated":')
        result = self.run_update()
        self.assertEqual(result["items_scanned"], 6)
        self.assertEqual(result["active_items"], 2)
        expected = dict.fromkeys(GENRES, 0.0)
        expected.update(sports=round(0.5 ** (168 / 36), 6), medical=0.5)
        self.assertEqual(result["genre_heat"], expected)

    def test_hot_blocks_join_by_id_and_exclude_notes(self):
        a, b = post(123), post(1234, 36)
        self.queue(a, dict(b, post_id=1234, queued_utc="2026-12-31T19:00:00-05:00"))
        self.drafts.write_text(
            draft(b, "Results of a\nclinical trial") + "Review: football\n> quantum\n"
            + draft(post(999), "earthquake") + draft(a, "A new black\nhole")
            + "## Other\n> AI benchmarks\n", encoding="utf-8")
        result = self.run_update()
        self.assertEqual(result["active_items"], 2)
        self.assertEqual(result["genre_heat"], {
            "space": 0.666667, "medical": 0.333333, "physics": 0.0,
            "ai_benchmark": 0.0, "earth": 0.0, "sports": 0.0,
        })
        self.assertEqual(result["genre_boost"]["medical"], 1.33)
        self.decide.assert_not_called()

    def test_plain_hot_paragraph_stops_before_reply(self):
        row = post(7)
        self.queue(row)
        self.drafts.write_text(
            f"## HOT {row['queued_utc']} @ExampleFeed {row['url']}?ref=example\n"
            "Gravitational waves\n\nSuggested reply about football\n")
        result = self.run_update()
        self.assertEqual(result["genre_boost"]["physics"], 4.0)
        self.assertEqual(result["genre_boost"]["sports"], 0.0)

    def test_offline_six_genres_and_mixed_votes(self):
        self.assertEqual(trend.GENRES, GENRES)
        rows = [post(i) for i in range(6)]
        self.queue(*rows, post(6, author="SpaceNews"), post(7, author="Mailbox"))
        texts = ["JWST", "vaccine", "quantum physics", "LLM benchmark",
                 "hurricane", "NBA basketball basketball"]
        self.drafts.write_text("".join(draft(r, t) for r, t in zip(rows, texts)))
        result = self.run_update()
        self.assertEqual(result["active_items"], 8)
        for genre in GENRES:
            expected = 2 / 7 if genre == "space" else 1 / 7
            self.assertAlmostEqual(result["genre_heat"][genre], expected, places=6)
        self.queue(post(1, author="NOAA"))
        self.drafts.write_text(draft(post(1), "AI benchmark"))
        result = self.run_update()
        self.assertEqual(result["genre_heat"]["earth"], 0.5)
        self.assertEqual(result["genre_heat"]["ai_benchmark"], 0.5)
        self.assertIs(result["decision_used"], False)
        self.assertIsNone(result["decision_provider"])
        self.assertIsNone(result["decision_model"])
        self.decide.assert_not_called()

    def test_missing_empty_and_unclassified_inputs(self):
        for rows in [None, [], [post(1, author="Mailbox")], [post(1, 200, "NBA")]]:
            if rows is not None:
                self.queue(*rows)
            result = self.run_update(offline=False)
            self.assertEqual(result["genre_heat"], dict.fromkeys(GENRES, 0.0))
            self.assertEqual(result["genre_boost"], dict.fromkeys(GENRES, 0.0))
            self.assertFalse(result["decision_used"])
        self.decide.assert_not_called()

    def test_live_blend_and_private_output_schema(self):
        row = post(1234567890123456789, age=36, author="PrivateExample")
        private = ["private-sentence", "@PrivateExample", "person@example.invalid",
                   "token-EXAMPLE", row["url"], row["post_id"]]
        self.queue(row)
        self.drafts.write_text(draft(row, "Mars " + " ".join(private)))
        self.decide.return_value = dict(decision(earth=0.8, space=0.2), debug=private)
        result = self.run_update(offline=False)
        self.decide.assert_called_once()
        (digest, questions), kwargs = self.decide.call_args
        self.assertEqual(kwargs["provider"], "gemini")
        self.assertEqual(kwargs["model"], "gemini-decision-1")
        self.assertEqual(questions["genre"]["type"], "choice")
        self.assertEqual(tuple(questions["genre"]["criteria"]), GENRES)
        self.assertEqual(json.loads(digest), [[0.5, ["mars"]]])
        self.assertEqual(set(result), {
            "updated_at_utc", "half_life_hours", "max_age_hours", "items_scanned",
            "active_items", "decision_used", "decision_provider", "decision_model",
            "genre_heat", "genre_boost",
        })
        self.assertEqual(result["updated_at_utc"], "2027-01-02T12:00:00Z")
        self.assertEqual(result["half_life_hours"], 36.0)
        self.assertEqual(result["max_age_hours"], 168.0)
        self.assertIs(result["decision_used"], True)
        self.assertEqual(result["decision_provider"], "gemini")
        self.assertEqual(result["decision_model"], "gemini-decision-1")
        self.assertEqual(result["genre_heat"]["space"], 0.4)
        self.assertEqual(result["genre_heat"]["earth"], 0.1)
        for field in ("genre_heat", "genre_boost"):
            self.assertEqual(tuple(result[field]), GENRES)
        for genre, heat in result["genre_heat"].items():
            self.assertTrue(0 <= heat <= 1)
            self.assertEqual(result["genre_boost"][genre], round(4 * heat, 2))
        for value in private + [row["author"]]:
            self.assertNotIn(value, self.out.read_text())
            self.assertNotIn(value, digest)

    def test_digest_is_bounded_and_newest_first(self):
        self.queue(post(99, 120, "NASA"), *(post(i, i, "NBA") for i in range(20, 0, -1)),
                   post(0, 0, "CERN"))
        self.decide.return_value = decision(physics=1)
        self.run_update(offline=False)
        digest = json.loads(self.decide.call_args.args[0])
        self.assertEqual(len(digest), 20)
        self.assertEqual(digest[0], [1.0, ["cern"]])
        self.assertNotIn("nasa", str(digest))

    def test_unavailable_or_invalid_decision_matches_offline(self):
        self.queue(post(1, 36, "NBA"))
        baseline = self.run_update()
        for response in [
            {"available": False}, None, decision(), decision(space=float("nan")),
            decision(space=True), decision(space=1.1), decision(earth=-0.1, space=1),
            decision(space=1, unexpected=0), dict(decision(earth=1), model="unexpected"),
            dict(decision(earth=1), provider="unexpected"),
        ]:
            with self.subTest(response=response):
                self.decide.return_value = response
                self.assertEqual(self.run_update(offline=False), baseline)
        self.decide.side_effect = RuntimeError("private-error")
        self.assertEqual(self.run_update(offline=False), baseline)

    def test_cli_path_overrides(self):
        row = dict(post(1), queued_utc=datetime.now(timezone.utc).isoformat())
        self.queue(row)
        self.drafts.write_text(draft(row, "Tennis"))
        trend.main(["--offline", "--hot-jsonl", str(self.hot),
                    "--reply-drafts", str(self.drafts), "--out", str(self.out)])
        self.assertEqual(json.loads(self.out.read_text())["genre_boost"]["sports"], 4.0)
        self.decide.assert_not_called()


if __name__ == "__main__":
    unittest.main()
