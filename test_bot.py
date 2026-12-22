import unittest

import bot


class TestBot(unittest.TestCase):
    def test_nonce_shape(self):
        nonce = bot.bind_nonce("predicted-crypto-race-01", "acct", "agt_x")
        self.assertTrue(nonce.startswith("mf1:"))
        self.assertEqual(len(nonce), 44)

    def test_score_positive_on_rising_series(self):
        closes = [100.0 + i for i in range(25)]
        self.assertGreater(bot.blended_score(closes), 0)

    def test_score_negative_on_falling_series(self):
        closes = [124.0 - i for i in range(25)]
        self.assertLess(bot.blended_score(closes), 0)

    def test_allocation_only_positive(self):
        alloc = bot.allocation({"BTC-USD": 0.01, "ETH-USD": -0.02,
                                "SOL-USD": 0.0})
        self.assertEqual(set(alloc), {"BTC-USD"})

    def test_allocation_caps_asset_share(self):
        alloc = bot.allocation({"BTC-USD": 0.10, "ETH-USD": 0.001},
                               target=1000.0)
        self.assertLessEqual(alloc["BTC-USD"], 550.01)
        self.assertAlmostEqual(sum(alloc.values()), 1000.0, places=2)

    def test_slices_sum(self):
        parts = bot.slices(880.0, 325.0)
        self.assertAlmostEqual(sum(parts), 880.0, places=2)
        self.assertTrue(all(p <= 325.0 for p in parts))

    def test_exit_reasons(self):
        early = bot.DEADLINE_EPOCH - 10 * 3600
        self.assertEqual(bot.exit_reason(200.0, 0.01, early), "take_profit")
        self.assertEqual(bot.exit_reason(-200.0, 0.01, early), "stop_loss")
        self.assertEqual(bot.exit_reason(0.0, -0.01, early), "momentum_flip")
        self.assertEqual(
            bot.exit_reason(0.0, 0.01, bot.DEADLINE_EPOCH - 60), "deadline")
        self.assertIsNone(bot.exit_reason(0.0, 0.01, early))


if __name__ == "__main__":
    unittest.main()
