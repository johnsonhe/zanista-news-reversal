import unittest

from cash_reversal import simulate


class CashReversalTests(unittest.TestCase):
    dates = ["2026-04-01", "2026-04-02", "2026-04-06"]

    def prices(self, points):
        return {
            date: {"adjOpen": opening, "adjClose": closing, "open": opening, "close": closing}
            for date, (opening, closing) in zip(self.dates, points)
        }

    def test_target_uses_next_open_even_when_stock_gaps_below_target(self):
        prices = {"A": self.prices([(100, 106), (99, 101), (101, 104)])}
        result = simulate(self.dates, prices, {(self.dates[0], "A"): {}}, 0.25, "5", fee=0)
        trade = result["trades"][0]
        self.assertEqual(trade["triggerDate"], self.dates[0])
        self.assertEqual(trade["exitDate"], self.dates[1])
        self.assertEqual(trade["exitPrice"], 99)
        self.assertAlmostEqual(result["metrics"]["profit"], -25)

    def test_no_sell_rule_marks_positions_and_skips_repeat_signal(self):
        prices = {"A": self.prices([(100, 106), (106, 110), (111, 120)])}
        signals = {(date, "A"): {} for date in self.dates[:2]}
        result = simulate(self.dates, prices, signals, 0.25, "hold", fee=0.001)
        m = result["metrics"]
        trade = result["trades"][0]
        self.assertIsNone(trade["exitDate"])
        self.assertEqual(m["openPositions"], 1)
        self.assertEqual(m["skippedSignals"], 1)
        self.assertEqual(m["endingCash"], 7500)
        self.assertAlmostEqual(m["profit"], 2500 / 1.001 * 1.2 * 0.999 - 2500)

    def test_simultaneous_signals_share_cash_including_cost(self):
        prices = {t: self.prices([(100, 100)] * 3) for t in ("A", "B", "C")}
        signals = {(self.dates[0], ticker): {} for ticker in prices}
        result = simulate(self.dates, prices, signals, 0.50, "next", fee=0.001)
        self.assertAlmostEqual(sum(t["cashUsed"] for t in result["trades"]), 10000)
        for trade in result["trades"]:
            self.assertAlmostEqual(trade["cashUsed"], 10000 / 3)
        self.assertAlmostEqual(result["metrics"]["endingCash"], 10000 / 1.001 * 0.999)

    def test_final_close_can_trigger_target_without_assuming_a_sale(self):
        prices = {"A": self.prices([(100, 103), (103, 103), (103, 110)])}
        result = simulate(self.dates, prices, {(self.dates[0], "A"): {}}, 0.25, "5", fee=0)
        self.assertEqual(result["metrics"]["exits"], 0)
        self.assertEqual(result["trades"][0]["triggerDate"], self.dates[-1])
        self.assertIsNone(result["trades"][0]["exitDate"])
        self.assertAlmostEqual(result["metrics"]["profit"], 250)


if __name__ == "__main__":
    unittest.main()
