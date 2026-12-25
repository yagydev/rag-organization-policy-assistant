import unittest

from scripts.evaluate import first_hit, refused, summarize


class EvaluateTests(unittest.TestCase):
    def test_first_hit(self):
        names = ["a.md", "46-Kafka.md"]
        self.assertEqual(first_hit(names, ["*kafka*"]), 2)
        self.assertEqual(first_hit(names, ["*redis*"]), 0)

    def test_refusal_is_read_from_the_opening(self):
        self.assertTrue(refused("The policy information was not found in the provided context."))
        self.assertFalse(refused("A consumer group splits partitions. " + "x" * 300 + " Lag is not mentioned."))

    def test_summary(self):
        rows = [{"expect": ["*"], "rank": 2, "refused": False}, {"expect": [], "rank": 0, "refused": True}]
        report = summarize(rows)
        self.assertEqual(report["source in top 5"], "1/1")
        self.assertEqual(report["mean reciprocal rank"], 0.5)
        self.assertEqual(report["refused when it should"], "1/1")


if __name__ == "__main__":
    unittest.main()
