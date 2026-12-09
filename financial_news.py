"""Search recent business RSS feeds. Uses only the Python standard library."""
import argparse
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.request import Request, urlopen

FEEDS = {
    "BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "The Guardian Business": "https://www.theguardian.com/business/rss",
}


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


def search(query):
    terms = words(query)
    if not terms:
        raise ValueError("Enter a company name or topic.")
    results = []
    errors = []
    for source, url in FEEDS.items():
        try:
            items = fetch(url)
        except (OSError, HTTPException, ET.ParseError, ValueError) as error:
            errors.append(f"{source} unavailable ({error})")
            continue
        for item in items:
            title = clean(item.findtext("title"))
            body = clean(item.findtext("description"))
            link = (item.findtext("link") or "").strip()
            if not title or not link.startswith(("https://", "http://")):
                continue
            headline_hits = terms & words(title)
            if not terms <= headline_hits | words(body):
                continue
            sentences = re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z0-9])", body) if body else []
            extract = max(sentences, key=lambda s: len(terms & words(s)), default="")
            story = Story(title, extract, source, item.findtext("pubDate") or "", link)
            results.append((len(headline_hits), story))
    seen = set()
    stories = []
    for _, story in sorted(results, key=lambda row: -row[0]):
        if story.link in seen:
            continue
        seen.add(story.link)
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
