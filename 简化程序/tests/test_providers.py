import tempfile
import unittest
from pathlib import Path

from aitc import marketdata
from aitc.data.providers import PROVIDERS, ProviderError, parse_sina_daily
from aitc.db import connect_initialized

DATE = "2026-12-26"

SAMPLE = (
    "var _J2705=(["
    '{"d":"2026-12-24","o":"2009.500","h":"2016.000","l":"1984.000","c":"2000.000","v":"22810","p":"45771","s":"2000.500"},'
    '{"d":"2026-12-25","o":"2001.000","h":"2010.000","l":"1990.000","c":"2005.500","v":"30000","p":"46000","s":"2004.000"}'
    "]);"
)


class FakeProvider:
    def fetch_daily(self, contract_id):
        if contract_id == "J2705":
            return parse_sina_daily(SAMPLE)
        return [
            {"ts": "2026-12-24", "open": 100.0, "high": 105.0, "low": 98.0, "close": 102.0, "volume": 10.0, "open_interest": 20.0},
            {"ts": "2026-12-25", "open": 102.0, "high": 108.0, "low": 101.0, "close": 106.0, "volume": 12.0, "open_interest": 22.0},
        ]


class TestSinaProvider(unittest.TestCase):
    def test_parse_daily_kline(self):
        bars = parse_sina_daily(SAMPLE)
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[-1]["ts"], "2026-12-25")
        self.assertAlmostEqual(bars[-1]["close"], 2005.5)
        self.assertAlmostEqual(bars[-1]["open_interest"], 46000.0)

    def test_parse_invalid_payload(self):
        self.assertEqual(parse_sina_daily("var x=([]);"), [])
        with self.assertRaises(ProviderError):
            parse_sina_daily("var x=();")


class TestRealDataStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = connect_initialized(Path(self.tmp.name) / "test.db")
        marketdata.seed_reference(self.conn)
        marketdata.generate_bars(self.conn, DATE)
        PROVIDERS["fake"] = FakeProvider

    def tearDown(self):
        PROVIDERS.pop("fake", None)
        self.conn.close()
        self.tmp.cleanup()

    def test_sync_and_prefer_real_bars(self):
        res = marketdata.sync_bars(self.conn, DATE, provider="fake", instrument_ids=["J"])
        self.assertEqual(res["data_version"], f"fake@{DATE}")
        self.assertEqual(res["contracts"][0]["contract_id"], "J2705")
        self.assertEqual(res["contracts"][0]["last_ts"], "2026-12-25")
        bars = marketdata.load_bars(self.conn, "J2705")
        self.assertEqual(len({b["ts"] for b in bars}), len(bars))
        last = bars[-1]
        self.assertNotEqual(last["source"], "synthetic")
        self.assertEqual(last["source"], "fake")
        self.assertAlmostEqual(last["close"], 2005.5)
        latest = marketdata.latest_bar(self.conn, "J2705")
        self.assertEqual(latest["source"], "fake")
        quality = self.conn.execute("SELECT COUNT(*) AS n FROM data_quality WHERE source='fake'").fetchone()["n"]
        self.assertEqual(quality, 1)

    def test_ensure_bars_synthetic_override(self):
        import os
        os.environ["AITC_DATA_PROVIDER"] = "synthetic"
        try:
            res = marketdata.ensure_bars(self.conn, DATE)
        finally:
            os.environ.pop("AITC_DATA_PROVIDER", None)
        self.assertEqual(res["provider"], "synthetic")


if __name__ == "__main__":
    unittest.main()
