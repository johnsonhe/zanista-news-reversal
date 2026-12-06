import unittest

from tune_reversal import eligible, frontier, rank_candidates, setups


class TuningTests(unittest.TestCase):
    def feature(self, **fields):
        return {
            "date": "2025-08-01", "shockReturn": -0.015, "shockZ": -1.0,
            "variants": {"material": {"D": 0.2, "qualifyingArticles": 2}},
            "strongestMaterialArticle": (-0.30, "Earnings"),
            "category": "Earnings", "feedState": "unverified", "shockDate": "2025-07-31",
            **fields,
        }

    def test_one_strong_article_qualifies_despite_positive_daily_average(self):
        data = {"AAPL": [self.feature()]}
        self.assertFalse(setups(data, 1.5, 1, "daily"))
        self.assertIn(("2025-08-01", "AAPL"), setups(data, 1.5, 1, "strongArticle"))
        self.assertFalse(setups(data, 2, 1, "strongArticle"))
        self.assertFalse(setups(data, 1.5, 1.5, "strongArticle"))

    def test_suspected_gap_blocks_news_trade(self):
        data = {"AAPL": [self.feature(feedState="suspected_gap")]}
        self.assertFalse(setups(data, 1.5, 1, "strongArticle"))
        self.assertTrue(setups(data, 1.5, 1, "priceOnly"))

    def candidate(self, ident, profit, sharpe, *, dates=5, exits=3, rule="5"):
        return {
            "id": ident, "rule": rule,
            "development": {
                "training": {"distinctBuyDates": 5},
                "validation": {"distinctBuyDates": dates, "exits": exits, "profit": profit, "sharpe": sharpe},
            },
            "test": {"profit": -profit, "sharpe": -sharpe},
        }

    def test_activity_floor_requires_multiple_buy_days_and_executed_exits(self):
        self.assertFalse(eligible(self.candidate("too few dates", 500, 2, dates=3)))
        self.assertFalse(eligible(self.candidate("too few exits", 500, 2, exits=2)))
        self.assertTrue(eligible(self.candidate("no scheduled exits", 500, 2, exits=0, rule="hold")))

    def test_objectives_and_frontier_use_validation_only(self):
        profit = self.candidate("profit", 500, 1)
        sharpe = self.candidate("sharpe", 300, 2)
        dominated = self.candidate("dominated", 250, 1.5)
        candidates = [sharpe, dominated, profit]
        by_profit = rank_candidates(candidates, "profit")
        self.assertEqual(by_profit[0], profit)
        self.assertEqual(rank_candidates(candidates, "sharpe")[0], sharpe)
        self.assertEqual(frontier(by_profit), ["profit", "sharpe"])


if __name__ == "__main__":
    unittest.main()
