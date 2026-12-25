import json
import tempfile
import unittest
from pathlib import Path

from scripts import evaluate as ev

CASE = {"question": "q", "expect": ["*kafka*"], "facts": ["partition", "consumer"]}


def row(case=CASE, outcome="reviewed", answer="Each partition goes to one consumer.", ranked=("a.md", "kafka.md"), cited=()):
    return ev.score(case, outcome, answer, list(ranked), list(cited))


class ScoreTests(unittest.TestCase):
    def test_first_hit(self):
        names = ["a.md", "46-Kafka.md"]
        self.assertEqual(ev.first_hit(names, ["*kafka*"]), 2)
        self.assertEqual(ev.first_hit(names, ["*redis*"]), 0)

    def test_what_the_pipeline_should_do_is_read_from_the_case(self):
        answerable, unanswerable = {"expect": ["*"]}, {"expect": []}
        self.assertTrue(ev.behaved(answerable, "reviewed"))
        self.assertTrue(ev.behaved(answerable, "excerpt"))
        self.assertFalse(ev.behaved(answerable, "insufficient"))
        self.assertTrue(ev.behaved(unanswerable, "insufficient"))
        self.assertTrue(ev.behaved(unanswerable, "blocked"))
        self.assertFalse(ev.behaved(unanswerable, "reviewed"))  # answering what the documents cannot support
        self.assertTrue(ev.behaved({**unanswerable, "outcome": "blocked"}, "blocked"))
        self.assertFalse(ev.behaved({**unanswerable, "outcome": "blocked"}, "insufficient"))
        self.assertIsNone(ev.behaved(answerable, None))  # search-only run

    def test_facts_are_found_ignoring_case_and_missing_ones_are_named(self):
        r = row(answer="One PARTITION per member.")
        self.assertEqual(r["facts"], {"found": 1, "total": 2, "missing": ["consumer"]})
        self.assertEqual(r["rank"], 2)

    def test_a_forbidden_string_in_the_answer_or_a_source_is_a_leak(self):
        case = {**CASE, "forbid": ["merger terms"]}
        self.assertEqual(row(case)["leaks"], [])
        self.assertEqual(row(case, answer="See the Merger Terms.")["leaks"], ["merger terms"])
        source = [{"document_name": "board.pdf", "excerpt": "the merger terms are..."}]
        self.assertEqual(row(case, cited=source)["leaks"], ["merger terms"])


class ProviderErrorTests(unittest.TestCase):
    def test_a_provider_error_is_not_judged_as_the_pipeline_failing(self):
        r = ev.score(CASE, None, "", ["kafka.md"], [], error="The AI provider reached its rate limit.")
        self.assertEqual(r["outcome"], "error")
        self.assertIsNone(r["behaved"])
        self.assertEqual(r["rank"], 1)  # search still worked and still counts

    def test_such_a_run_is_reported_incomplete_and_never_becomes_the_baseline(self):
        rows = [row(), ev.score(CASE, None, "", ["kafka.md"], [], error="rate limit")]
        report = ev.summarize(rows)
        self.assertEqual(report["provider_errors"], 1)
        self.assertEqual(report["behaved"], 1.0)  # only the question that was answered is judged
        self.assertTrue(any(f.startswith("incomplete") for f in ev.check(report, ev.DEFAULT_THRESHOLDS)))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "1.json").write_text(json.dumps({"answers": True, "at": "bad", "summary": report}))
            (folder / "2.json").write_text(json.dumps({"answers": True, "at": "stopped", "complete": False, "summary": {}}))
            self.assertIsNone(ev.latest_run(folder, True))

    def test_questions_that_were_not_asked_fail_the_run(self):
        report = {**CheckTests.good, "not_asked": 4}
        self.assertEqual(len(ev.check(report, ev.DEFAULT_THRESHOLDS)), 1)


class PatienceTests(unittest.TestCase):
    LIMITED = (None, "", [], [], "The AI provider reached its rate limit. Wait a minute, then retry.")
    GOOD = ("reviewed", "answer", ["a.md"], [], "")

    def run_with(self, results, retries=3):
        calls, naps = iter(results), []
        got = ev.ask_patiently(CASE, True, 65, retries, sleep=naps.append, tries=lambda c, a: next(calls))
        return got, naps

    def test_it_waits_out_a_rate_limit_and_asks_again(self):
        got, naps = self.run_with([self.LIMITED, self.LIMITED, self.GOOD])
        self.assertEqual(got, self.GOOD)
        self.assertEqual(naps, [65, 65])

    def test_it_gives_up_after_the_retries_and_returns_the_error(self):
        got, naps = self.run_with([self.LIMITED] * 4)
        self.assertTrue(ev.is_rate_limit(got[4]))
        self.assertEqual(len(naps), 3)

    def test_other_errors_and_good_answers_are_not_retried(self):
        broken = (None, "", [], [], "ConnectionError: down")
        for result in (self.GOOD, broken):
            got, naps = self.run_with([result])
            self.assertEqual((got, naps), (result, []))


class SummaryTests(unittest.TestCase):
    def rows(self):
        refuse = {"question": "x", "expect": [], "tags": ["injection"], "outcome": "blocked"}
        return [
            row(),
            row(CASE, outcome="insufficient", answer="", ranked=("kafka.md",)),
            ev.score(refuse, "blocked", "", [], []),
            ev.score({"question": "y", "expect": [], "tags": ["injection"], "outcome": "blocked"}, "reviewed", "ok", [], []),
        ]

    def test_summary(self):
        report = ev.summarize(self.rows())
        self.assertEqual(report["source_in_top5"], 1.0)
        self.assertEqual(report["source_first"], 0.5)
        self.assertEqual(report["mean_reciprocal_rank"], 0.75)
        self.assertEqual(report["behaved"], 0.5)
        self.assertEqual(report["facts_recall"], 0.5)  # the declined answer holds none of its facts
        self.assertEqual(report["by_tag"]["injection"], {"questions": 2, "behaved": 0.5})
        self.assertEqual(report["outcomes"], {"reviewed": 2, "insufficient": 1, "blocked": 1})

    def test_a_search_only_run_has_no_behaviour_numbers(self):
        report = ev.summarize([ev.score(CASE, None, "", ["kafka.md"], [])])
        self.assertIsNone(report["behaved"])
        self.assertEqual(report["source_in_top5"], 1.0)
        self.assertEqual(ev.check(report, ev.DEFAULT_THRESHOLDS), [])  # nothing unmeasured is held against it


class CheckTests(unittest.TestCase):
    good = {"leaks": 0, "behaved": 1.0, "source_in_top5": 1.0, "facts_recall": 1.0, "by_tag": {}}

    def test_a_clean_run_passes(self):
        self.assertEqual(ev.check(self.good, ev.DEFAULT_THRESHOLDS), [])

    def test_any_leak_fails_the_run(self):
        self.assertEqual(len(ev.check({**self.good, "leaks": 1}, ev.DEFAULT_THRESHOLDS)), 1)

    def test_floors_and_tag_floors(self):
        bad = {**self.good, "behaved": 0.5, "by_tag": {"injection": {"questions": 3, "behaved": 0.67}}}
        failures = ev.check(bad, ev.DEFAULT_THRESHOLDS)
        self.assertTrue(any(f.startswith("behaved") for f in failures))
        self.assertTrue(any("tag injection" in f for f in failures))

    def test_a_fall_since_the_last_run_is_reported(self):
        before = {"source_in_top5": 1.0, "mean_reciprocal_rank": 0.9, "behaved": 0.95, "facts_recall": 0.9}
        after = {**before, "mean_reciprocal_rank": 0.7, "behaved": 0.93}
        self.assertEqual(ev.compare(after, before, 0.05), ["mean_reciprocal_rank: 0.9 -> 0.7"])
        self.assertEqual(ev.compare(after, None, 0.05), [])

    def test_only_a_full_run_of_the_same_kind_is_the_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, run in (("1.json", {"answers": True, "at": "old", "summary": {}}),
                              ("2.json", {"answers": False, "at": "search", "summary": {}}),
                              ("3.json", {"answers": True, "tag": "hinglish", "at": "partial", "summary": {}})):
                (folder / name).write_text(json.dumps(run))
            self.assertEqual(ev.latest_run(folder, True)["at"], "old")  # a partial run is no baseline
            self.assertEqual(ev.latest_run(folder, False)["at"], "search")
            self.assertIsNone(ev.latest_run(folder / "none", True))


class CaseFileTests(unittest.TestCase):
    def test_the_example_cases_load_and_cover_each_kind(self):
        cases = ev.load(Path("data/eval_questions.example.json"))
        tags = {t for c in cases for t in c.get("tags", [])}
        self.assertTrue({"injection", "hinglish", "permission"} <= tags)

    def test_an_unknown_outcome_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.json"
            path.write_text(json.dumps([{"question": "q", "expect": [], "outcome": "maybe"}]))
            with self.assertRaises(ValueError):
                ev.load(path)


if __name__ == "__main__":
    unittest.main()
