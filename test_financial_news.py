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
        with patch.object(news, "urlopen", side_effect=responses):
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
        status, output, errors = self.search("oil", [OSError("offline"), io.BytesIO(FEED)])
        self.assertEqual(status, 0)
        self.assertIn("No matching stories", output)
        self.assertIn("BBC Business unavailable", errors)

    def test_all_sources_unavailable(self):
        status, _, errors = self.search("oil", [io.BytesIO(b"bad XML"), OSError("offline")])
        self.assertEqual(status, 1)
        self.assertEqual(errors.count("unavailable"), 2)

    def test_empty_query(self):
        self.assertEqual(self.search(" ", [])[0], 2)
