import unittest
from datetime import datetime, timezone

from market_news import MarketNewsService, parse_alpha_vantage, parse_rss


class MarketNewsTests(unittest.TestCase):
    def test_parse_alpha_vantage_normalizes_sentiment_and_assets(self):
        payload = {
            "feed": [{
                "title": "Bitcoin and gold rise as the dollar weakens",
                "url": "https://example.com/market-news",
                "time_published": "20260621T083000",
                "summary": "Risk assets advanced in early trading.",
                "source": "Example Finance",
                "overall_sentiment_score": "0.32",
                "topics": [{"topic": "Financial Markets", "relevance_score": "0.8"}],
                "ticker_sentiment": [
                    {"ticker": "CRYPTO:BTC", "relevance_score": "0.9"},
                    {"ticker": "FOREX:USD", "relevance_score": "0.7"},
                    {"ticker": "XAU", "relevance_score": "0.6"},
                ],
            }]
        }
        article = parse_alpha_vantage(payload)[0]
        self.assertEqual("positive", article["sentiment"])
        self.assertEqual(["BTC", "USD", "XAUUSD"], article["assets"])
        self.assertEqual("crypto", article["market"])
        self.assertEqual("alpha_vantage", article["source_key"])

    def test_parse_rss_supports_standard_rss_items(self):
        payload = b"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><item>
          <title>Federal Reserve issues FOMC statement on interest rates</title>
          <link>https://www.federalreserve.gov/example.htm</link>
          <description><![CDATA[The Committee discussed inflation and monetary policy.]]></description>
          <pubDate>Sun, 21 Jun 2026 08:30:00 GMT</pubDate>
        </item></channel></rss>"""
        source = {"name": "Federal Reserve", "logo": "FED", "url": "https://example.com/rss"}
        article = parse_rss(payload, "fed", source)[0]
        self.assertTrue(article["official"])
        self.assertEqual("forex", article["market"])
        self.assertIn("USD", article["assets"])
        self.assertEqual(9, article["impact"])
        self.assertEqual(datetime(2026, 6, 21, 8, 30, tzinfo=timezone.utc).isoformat(), article["published_at"])

    def test_missing_alpha_vantage_key_is_reported_without_network(self):
        service = MarketNewsService()
        service.api_key = ""
        articles, status = service._fetch_alpha_vantage()
        self.assertEqual([], articles)
        self.assertFalse(status["configured"])
        self.assertIn("ALPHA_VANTAGE_API_KEY", status["error"])


if __name__ == "__main__":
    unittest.main()
