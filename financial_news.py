"""Search recent business RSS feeds. Uses only the Python standard library."""
import argparse
import re
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

FEEDS = {
    "BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "The Guardian Business": "https://www.theguardian.com/business/rss",
    "Financial Times Markets": "https://www.ft.com/markets?format=rss",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "Google News": "https://news.google.com/rss/search",
}

# Each group can match either the ticker or the name used in headlines.
COMPANIES = (
    ("AAPL", "Apple"), ("MSFT", "Microsoft"), ("NVDA", "Nvidia"),
    ("TSLA", "Tesla"), ("AMZN", "Amazon"), ("META", "Meta Platforms", "Meta"),
    ("GOOGL", "GOOG", "Alphabet", "Google"), ("BRK.B", "BRK-B", "Berkshire Hathaway"),
    ("JPM", "JPMorgan", "JPMorgan Chase"), ("NFLX", "Netflix"),
    ("AMD", "Advanced Micro Devices"), ("TSM", "TSMC", "Taiwan Semiconductor"),
)


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in {"p", "br", "li", "div"}:
            self.parts.append("\n")


def clean(value):
    parser = PlainText()
    parser.feed(value or "")
    parser.close()
    lines = "".join(parser.parts).splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())


def words(text):
    return set(re.findall(r"\w+", text.casefold()))


def fetch(url):
    request = Request(url, headers={"User-Agent": "FinancialNewsReader/1.0"})
    with urlopen(request, timeout=10) as response:
        root = ET.parse(response).getroot()
    channel = root.find("channel")
    if channel is None:
        raise ValueError("Expected an RSS channel")
    return channel.findall("item")


@dataclass(frozen=True)
class Story:
    title: str
    extract: str
    source: str
    date: str
    link: str


def query_patterns(query):
    """Build interchangeable name/ticker phrases and keep other terms mandatory."""
    remaining = query
    groups = []
    google_terms = []
    for names in COMPANIES:
        alternatives = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
        pattern = re.compile(r"(?<!\w)(?:" + alternatives + r")(?!\w)", re.I)
        if pattern.search(remaining):
            groups.append(pattern)
            google_terms.append("(" + " OR ".join(f'"{name}"' for name in names) + ")")
            remaining = pattern.sub(" ", remaining)
    for token in dict.fromkeys(re.findall(r"\w+", remaining.casefold())):
        groups.append(re.compile(r"(?<!\w)" + re.escape(token) + r"(?!\w)", re.I))
        google_terms.append(token)
    if not groups:
        raise ValueError("Enter a company name, ticker or topic.")
    if not any(term.startswith("(") for term in google_terms) and re.fullmatch(
        r"\$?[A-Z]{1,5}(?:[.-][A-Z]{1,2})?", query.strip()
    ):
        google_terms.append("stock")
    return groups, " ".join(google_terms)


def published(date):
    try:
        parsed = parsedate_to_datetime(date)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except (TypeError, ValueError, OverflowError):
        return float("-inf")


def canonical_link(link):
    parts = urlsplit(link)
    params = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
              if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"),
                       urlencode(sorted(params)), ""))


def search(query):
    patterns, google_query = query_patterns(query)
    feeds = FEEDS.copy()
    feeds["Google News"] += "?" + urlencode({
        "q": google_query + " when:30d", "hl": "en-US", "gl": "US", "ceid": "US:en",
    })
    results = []
    errors = []
    with ThreadPoolExecutor(max_workers=len(feeds)) as pool:
        requests = {source: pool.submit(fetch, url) for source, url in feeds.items()}
        for source, future in requests.items():
            try:
                items = future.result()
            except (OSError, HTTPException, ET.ParseError, ValueError) as error:
                errors.append(f"{source} unavailable ({error})")
                continue
            for item in items:
                publisher = clean(item.findtext("source")) or source
                title = clean(item.findtext("title"))
                body = clean(item.findtext("description"))
                if source == "Google News":
                    title = title.removesuffix(" - " + publisher)
                    # Google descriptions often list related headlines from other articles.
                    body = ""
                link = (item.findtext("link") or "").strip()
                if not title or not link.startswith(("https://", "http://")):
                    continue
                if not all(p.search(title) or p.search(body) for p in patterns):
                    continue
                def hits(text):
                    return sum(bool(pattern.search(text)) for pattern in patterns)

                sentences = re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z0-9])", body)
                story = Story(title, max(sentences, key=hits), publisher,
                              item.findtext("pubDate") or "", link)
                results.append(((hits(title), published(story.date), source != "Google News"), story))
    links = set()
    headlines = set()
    stories = []
    for _, story in sorted(results, key=lambda row: row[0], reverse=True):
        link = canonical_link(story.link)
        headline = tuple(re.findall(r"\w+", story.title.casefold()))
        duplicate = link in links or headline in headlines
        links.add(link)
        headlines.add(headline)
        if duplicate:
            continue
        stories.append(story)
        if len(stories) == 5:
            break
    return stories, errors


def report(query):
    try:
        stories, errors = search(query)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    for error in errors:
        print(error, file=sys.stderr)
    if len(errors) == len(FEEDS):
        return 1
    for story in stories:
        print(story.title)
        if story.extract and story.extract != story.title:
            print(story.extract)
        print(" | ".join(filter(None, (story.source, story.date))))
        print(story.link, end="\n\n")
    if not stories:
        print("No matching stories in the available recent feeds.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keywords", nargs="*", help="Company or topic to search for")
    args = parser.parse_args()
    try:
        query = " ".join(args.keywords) if args.keywords else input("Company or topic: ")
    except EOFError:
        parser.error("Supply a company name or topic")
    return report(query)


if __name__ == "__main__":
    sys.exit(main())
