import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import financial_news as news


FEED = b"""<rss><channel>
<item><title>Acme results</title>
<description><![CDATA[<p>Board meets today</p><p>ACME profit rose 12%.</p>]]></description>
<link>https://example.org/results</link></item>
<item><title>Acme profits warning</title><link>https://example.org/warning</link></item>
</channel></rss>"""


class NewsTests(unittest.TestCase):
    def search(self, query, responses):
        output, errors = io.StringIO(), io.StringIO()
        def open_feed(request, timeout):
            for index, url in enumerate(news.FEEDS.values()):
                if request.full_url.startswith(url):
                    response = responses[index]
                    if isinstance(response, Exception):
                        raise response
                    return response
            self.fail("Unexpected feed URL")

        with patch.object(news, "urlopen", side_effect=open_feed):
            with redirect_stdout(output), redirect_stderr(errors):
                status = news.report(query)
        return status, output.getvalue(), errors.getvalue()

    def test_relevant_excerpt_and_unique_source_link(self):
        status, output, _ = self.search("acme profit", [io.BytesIO(FEED) for _ in news.FEEDS])
        self.assertEqual(status, 0)
        self.assertIn("ACME profit rose 12%.", output)
        self.assertEqual(output.count("https://example.org/results"), 1)
        self.assertNotIn("Board meets", output)
        self.assertNotIn("warning", output)

    def test_no_matches_and_partial_outage(self):
        status, output, errors = self.search("oil", [OSError("offline")] + [io.BytesIO(FEED) for _ in range(len(news.FEEDS)-1)])
        self.assertEqual(status, 0)
        self.assertIn("No matching stories", output)
        self.assertIn("BBC Business unavailable", errors)

    def test_all_sources_unavailable(self):
        status, _, errors = self.search("oil", [io.BytesIO(b"bad XML")] + [OSError("offline")] * (len(news.FEEDS)-1))
        self.assertEqual(status, 1)
        self.assertEqual(errors.count("unavailable"), len(news.FEEDS))

    def test_empty_query(self):
        self.assertEqual(self.search(" ", [])[0], 2)

    def test_ranking_and_duplicate_keys(self):
        from xml.etree.ElementTree import fromstring

        def item(title, link, day, body="", source=""):
            return fromstring(f"<item><title>{title}</title><description>{body}</description>"
                              f"<link>https://example.org/{link}</link><source>{source}</source>"
                              f"<pubDate>{day} Dec 2026 12:00:00 GMT</pubDate></item>")

        direct = [
            item("Apple earnings advance", "one?utm_source=rss", 7),
            item("Apple earnings advance!", "one", 6),
            item("Apple earnings preview", "two", 8),
            item("Apple outlook", "three", 9, "Earnings rose."),
            item("Other earnings", "four", 9),
        ]
        google = [item("Apple earnings preview - Wire", "opaque", 8, source="Wire")]
        def feed(url):
            if url == news.FEEDS["BBC Business"]:
                return direct
            if url.startswith(news.FEEDS["Google News"]):
                from urllib.parse import parse_qs, urlsplit
                query = parse_qs(urlsplit(url).query)["q"][0]
                self.assertIn('"AAPL" OR "Apple"', query)
                return google
            return []

        with patch.object(news, "fetch", side_effect=feed):
            stories, errors = news.search("$aapl earnings")
        self.assertEqual(errors, [])
        self.assertEqual([story.title for story in stories],
                         ["Apple earnings preview", "Apple earnings advance", "Apple outlook"])
        self.assertEqual(stories[0].link, "https://example.org/two")

    def test_company_name_matches_ticker_and_unknown_symbol_matches_literally(self):
        groups, _ = news.query_patterns("Berkshire Hathaway")
        self.assertTrue(all(p.search("BRK.B advances") for p in groups))
        groups, _ = news.query_patterns("PLTR")
        self.assertTrue(all(p.search("PLTR advances") for p in groups))
        self.assertFalse(all(p.search("XPLTR") for p in groups))

    def test_missing_or_invalid_dates_sort_last(self):
        self.assertEqual(news.published(""), news.published("unknown"))
        self.assertGreater(news.published("1 Dec 2025 12:00:00 GMT"), news.published(""))
