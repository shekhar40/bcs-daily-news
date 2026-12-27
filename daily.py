"""Builds docs/daily/YYYY-MM-DD.json from openly licensed sources.

Only sources whose licence allows republishing are used. See README.md.
"""
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).parent
OUT = ROOT / "docs"
DHAKA = timezone(timedelta(hours=6))
KEEP_DAYS = 30
REPO = os.environ.get("GITHUB_REPOSITORY")
AGENT = "BcsDailyNewsBot/1.0" + (f" (+https://github.com/{REPO})" if REPO else "")

CREDITS = [
    {"name": "Wikipedia: Portal:Current events",
     "url": "https://en.wikipedia.org/wiki/Portal:Current_events",
     "licence": "CC BY-SA 4.0",
     "licenceUrl": "https://creativecommons.org/licenses/by-sa/4.0/",
     "changes": "Citations moved to links; items sorted into two lists."},
    {"name": "Wikipedia: Bangladesh by year, Selected anniversaries",
     "url": "https://en.wikipedia.org/wiki/Wikipedia:Selected_anniversaries",
     "licence": "CC BY-SA 4.0",
     "licenceUrl": "https://creativecommons.org/licenses/by-sa/4.0/",
     "changes": "Citations removed; selected by date."},
    {"name": "The Conversation", "url": "https://theconversation.com/",
     "licence": "CC BY-ND 4.0",
     "licenceUrl": "https://creativecommons.org/licenses/by-nd/4.0/",
     "changes": "Headlines and links only."},
    {"name": "Global Voices", "url": "https://globalvoices.org/",
     "licence": "CC BY 3.0",
     "licenceUrl": "https://creativecommons.org/licenses/by/3.0/",
     "changes": "Headlines and links only."},
    {"name": "Open English WordNet 2024", "url": "https://en-word.net/",
     "licence": "CC BY 4.0",
     "licenceUrl": "https://creativecommons.org/licenses/by/4.0/",
     "changes": "Shortened to one sense."},
    {"name": "Wiktionary", "url": "https://en.wiktionary.org/",
     "licence": "CC BY-SA 4.0",
     "licenceUrl": "https://creativecommons.org/licenses/by-sa/4.0/",
     "changes": "Shortened to one sense."},
]


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for last in (False, True):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            wait = error.headers.get("Retry-After", "30")
            if last or error.code != 429 or not wait.isdigit() or int(wait) > 120:
                raise
            time.sleep(int(wait))


def api(site, **params):
    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    return json.loads(fetch(f"https://{site}/w/api.php?{query}"))


# --- News -----------------------------------------------------------------

class _Events(HTMLParser):
    """Collects each innermost bullet with its section, topics and sources."""

    def __init__(self):
        super().__init__()
        self.section, self.items, self.stack = "", [], []
        self.bold = self.link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "li":
            self.stack.append({"text": "", "sources": [], "parent": False})
        elif tag == "ul" and self.stack:
            self.stack[-1]["parent"] = True
        elif tag == "b" and not self.stack:
            self.bold = ""
        elif tag == "a" and self.stack and "external" in (attrs.get("class") or ""):
            self.link = {"name": "", "url": attrs.get("href", "")}

    def handle_data(self, data):
        if self.link is not None:
            self.link["name"] += data
        elif self.stack:
            if not self.stack[-1]["parent"]:
                self.stack[-1]["text"] += data
        elif self.bold is not None:
            self.bold += data

    def handle_endtag(self, tag):
        if tag == "a" and self.link is not None:
            link, self.link = self.link, None
            link["name"] = clean(link["name"]).strip("()")
            if link["url"].startswith("https://") and link["name"]:
                self.stack[-1]["sources"].append(link)
        elif tag == "b" and self.bold is not None:
            self.section, self.bold = clean(self.bold), None
        elif tag == "li" and self.stack:
            item = self.stack.pop()
            if not item["parent"] and item["sources"]:
                topics = [clean(i["text"]) for i in self.stack if clean(i["text"])]
                self.items.append((self.section, topics, item))


def clean(text):
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return re.sub(r"\s+([.,;:])", r"\1", text)


def parse_events(page, day):
    """News items from the HTML of one Current events day."""
    parser = _Events()
    parser.feed(page)
    news, seen = [], set()
    for section, topics, item in parser.items:
        text = clean(re.sub(r"\(\s*\)", "", item["text"]))
        key = re.sub(r"\W+", "", text.lower())[:80]
        if len(text) < 30 or key in seen:
            continue
        seen.add(key)
        about = " ".join([*topics, text])
        local = re.search(r"\bBangladesh|\bDhaka\b|\bChittagong\b|\bChattogram\b", about)
        news.append({
            "id": f"wp-{day}-{len(news) + 1}",
            "area": "bangladesh" if local else "international",
            "subjectId": "pre.bangladesh" if local else "pre.international",
            "section": section,
            "topic": topics[-1] if topics else "",
            "text": text,
            "date": day,
            "sources": item["sources"][:3],
            "credit": "Wikipedia",
            "creditUrl": "https://en.wikipedia.org/wiki/Portal:Current_events/"
                         + day_title(day),
        })
    return news


def day_title(day):
    date = datetime.strptime(day, "%Y-%m-%d")
    return f"{date.year}_{date.strftime('%B')}_{date.day}"


def news_for(day):
    data = api("en.wikipedia.org", action="parse", prop="text",
               page="Portal:Current_events/" + day_title(day))
    return parse_events(data["parse"]["text"], day)


def parse_timeline(page, year, first, last):
    """Dated bullets of "<year> in Bangladesh" from [first] to [last]."""
    news = []
    for item in re.findall(r"(?s)<li[^>]*>(.*?)</li>", page):
        text = clean(re.sub(r"<[^>]+>", "", re.sub(r"(?s)<sup.*?</sup>|<style.*?</style>", "",
                                                   item)))
        match = re.match(r"(\d{1,2}) ([A-Z][a-z]+)(?: ?[–-] ?\d{1,2} [A-Z][a-z]+)? ?[–-] ?(.{30,})",
                         text)
        if not match:
            continue
        try:
            day = datetime.strptime(f"{match[1]} {match[2]} {year}", "%d %B %Y")
        except ValueError:
            continue
        day = day.strftime("%Y-%m-%d")
        if first <= day <= last:
            news.append({
                "id": f"by-{day}-" + re.sub(r"\W+", "", match[3].lower())[:40],
                "area": "bangladesh", "subjectId": "pre.bangladesh", "section": "",
                "topic": "", "text": match[3], "date": day, "sources": [],
                "credit": "Wikipedia",
                "creditUrl": f"https://en.wikipedia.org/wiki/{year}_in_Bangladesh"})
    return news


def timeline(first, last):
    year = last[:4]
    data = api("en.wikipedia.org", action="parse", prop="text", redirects=1,
               page=f"{year} in Bangladesh")
    return parse_timeline(data["parse"]["text"], year, first, last)


def history(today):
    """What happened on this date, as chosen by Wikipedia's editors."""
    month, day = today[5:7], today[8:]
    data = json.loads(fetch("https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/"
                            f"{month}/{day}"))
    name = datetime.strptime(today, "%Y-%m-%d").strftime("%B") + f"_{int(day)}"
    events = [e for e in data["selected"] if isinstance(e.get("year"), int) and e.get("text")]
    return [{"id": f"otd-{today}-{e['year']}-{i}", "area": "history",
             "subjectId": "pre.international", "section": "", "topic": str(e["year"]),
             "text": clean(e["text"]), "date": today, "sources": [], "credit": "Wikipedia",
             "creditUrl": f"https://en.wikipedia.org/wiki/{name}"}
            for i, e in enumerate(events[:12])]


# --- Opinion --------------------------------------------------------------

def parse_feed(xml, language):
    items = []
    for item in ElementTree.fromstring(xml).iter("item"):
        get = lambda tag: item.findtext(tag) or ""
        url = get("link").strip()
        if not url.startswith("https://"):
            continue
        items.append({
            "id": "gv-" + re.sub(r"\W+", "-", url.split("//", 1)[1]).strip("-"),
            "title": clean(get("title")),
            "author": clean(get("{http://purl.org/dc/elements/1.1/}creator")),
            "url": url,
            "language": language,
            "source": "Global Voices",
            "date": parsedate_to_datetime(get("pubDate")).astimezone(DHAKA)
                    .strftime("%Y-%m-%d"),
            # Read for choosing words, never published.
            "_body": re.sub(r"<[^>]+>", " ", html.unescape(
                get("{http://purl.org/rss/1.0/modules/content/}encoded"))),
        })
    return items


def parse_atom(xml, source, limit):
    """Headlines of an Atom feed."""
    atom = "{http://www.w3.org/2005/Atom}"
    items = []
    for entry in ElementTree.fromstring(xml).iter(atom + "entry"):
        link = entry.find(f"{atom}link[@rel='alternate']")
        url = link.get("href", "") if link is not None else ""
        published = entry.findtext(atom + "published") or ""
        if not url.startswith("https://") or not published:
            continue
        author = clean(entry.findtext(f"{atom}author/{atom}name") or "")
        items.append({
            "id": "op-" + re.sub(r"\W+", "-", url.split("//", 1)[1]).strip("-"),
            "title": clean(entry.findtext(atom + "title") or ""),
            "author": author.split(",")[0], "url": url, "language": "en",
            "source": source,
            "date": datetime.fromisoformat(published.replace("Z", "+00:00"))
                    .astimezone(DHAKA).strftime("%Y-%m-%d")})
    return items[:limit]


# --- Words ----------------------------------------------------------------

# Read in memory to see which words the papers use; nothing of the text is
# published. Papers whose terms or robots.txt do not allow this are left out.
ENGLISH_PAPERS = [
    "https://www.dhakatribune.com/feed/opinion",
    "https://www.thedailystar.net/opinion/rss.xml",
    "https://www.thedailystar.net/opinion/views/rss.xml",
]
BANGLA_PAPERS = ["https://samakal.com/news_sitemap.xml"]


def paper_text(url):
    """Titles and short descriptions of a feed or a news site map."""
    page = re.sub(r"<!\[CDATA\[|\]\]>", " ", fetch(url).decode("utf8", "ignore"))
    kept = re.findall(r"(?s)<(?:title|description|news:title)>(.*?)</", page)
    return re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(" \n ".join(kept))))


def papers(urls):
    return " ".join(attempt(f"paper {url}", lambda: paper_text(url), "") for url in urls)


def english_words(text, dictionary, used, rng):
    found = {w for w in re.findall(r"\b[a-z]{6,}\b", text)} & dictionary.keys()
    words = sorted(found - used)
    rng.shuffle(words)
    # Complete entries teach more, so they go first.
    words.sort(key=lambda w: -(bool(dictionary[w]["example"])
                               + bool(dictionary[w]["antonyms"])))
    return words


def wiktionary(titles):
    pages = {}
    for start in range(0, len(titles), 50):
        data = api("en.wiktionary.org", action="query", prop="revisions",
                   rvprop="content", rvslots="main",
                   titles="|".join(titles[start:start + 50]))
        for page in data["query"]["pages"]:
            if "revisions" in page:
                pages[page["title"]] = page["revisions"][0]["slots"]["main"]["content"]
        time.sleep(5)
    return pages


def bengali_translations(wikitext, part):
    """Bangla for a word's first sense in the given part of speech."""
    section = re.search(rf"(?s)={{3,4}}{part.capitalize()}={{3,4}}(.*?)(?=\n={{3,4}}"
                        rf"(?:Noun|Verb|Adjective|Adverb)=|\Z)", wikitext)
    first = section and re.search(r"(?s)\{\{trans-top.*?\{\{trans-bottom", section[1])
    line = first and re.search(r"\* Bengali:(.*)", first[0])
    return re.findall(r"\{\{tt?\+?\|bn\|([^|}]+)", line[1])[:2] if line else []


def bengali_entry(wikitext):
    """(part of speech, meaning, synonyms, antonyms), or None if unclear."""
    language = re.search(r"(?s)(?:^|\n)==Bengali==(.*?)(?=\n==[^=]|\Z)", wikitext)
    entry = language and re.search(
        r"(?s)={3,4}(Noun|Verb|Adjective|Adverb)={3,4}\n(.*?)(?=\n={3,}|\Z)", language[1])
    line = entry and re.search(r"\n# (.+)", entry[2])
    if not line:
        return None
    meaning = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", line[1])
    meaning = clean(meaning.replace("'''", "").replace("''", ""))
    if re.search(r"[{}\[\]<>]", meaning) or not 3 <= len(meaning) <= 120:
        return None

    def related(kind):
        match = re.search(rf"\{{\{{{kind}\|bn\|([^}}]*)\}}\}}", entry[2])
        words = match[1].split("|") if match else []
        return [w for w in words if re.fullmatch(r"[\u0980-\u09ff ]+", w)][:3]

    return entry[1].lower(), meaning, related("syn"), related("ant")


def pick_english(text, dictionary, used, rng, count=12):
    candidates = english_words(text, dictionary, used, rng)[:150]
    pages = wiktionary(candidates) if candidates else {}
    words = []
    for word in candidates:
        entry = dictionary[word]
        bangla = bengali_translations(pages.get(word, ""), entry["pos"])
        if bangla:
            words.append({"word": word, "language": "en", **entry,
                          "bangla": bangla, "credit": "Open English WordNet, Wiktionary",
                          "url": f"https://en.wiktionary.org/wiki/{word}"})
        if len(words) == count:
            break
    return words


def pick_bangla(text, used, rng, count=8):
    found = sorted(set(re.findall(r"[\u0980-\u09ff]{5,}", text)) - used)
    rng.shuffle(found)
    words, spare = [], []
    for title, page in wiktionary(found[:150]).items():
        entry = bengali_entry(page)
        if entry:
            part, meaning, synonyms, antonyms = entry
            (words if synonyms or antonyms else spare).append({
                "word": title, "language": "bn", "pos": part, "meaning": meaning,
                "synonyms": synonyms, "antonyms": antonyms, "example": "",
                "bangla": [], "credit": "Wiktionary",
                "url": "https://en.wiktionary.org/wiki/" + urllib.parse.quote(title)})
    return (words + spare)[:count]


# --- Next BCS -------------------------------------------------------------

PSC = "https://bpsc.gov.bd"
PSC_PAGES = [
    "/pages/psc-exams?filters=%7B%22exam_type%22%3A%20%22691995ee933eb65569ddc1ba%22%7D",
    "/pages/notices",
]


def parse_notices(page):
    """Titles, dates and links of the BCS notices in a table of the PSC site."""
    notices = []
    page = re.sub(r"(?s)<!--.*?-->", "", page)
    for row in re.findall(r'(?s)<tr class="table-tr">(.*?)</tr>', page):
        title = re.search(r'(?s)data-column="title"[^>]*>(.*?)</td>', row)
        day = re.search(r"([০-৯]{2})-([০-৯]{2})-([০-৯]{4})", row)
        path = re.search(r'href="(/pages/[^"]+)"', row)
        if not (title and day and path):
            continue
        title = clean(re.sub(r"<[^>]+>", " ", title[1]))
        if not re.search(r"বি\.?\s*সি\.?\s*এস", title):
            continue
        notices.append({"title": title,
                        "date": "-".join(str(int(p)).zfill(2) for p in reversed(day.groups())),
                        "url": PSC + urllib.parse.quote(html.unescape(path[1]), safe="/%")})
    return notices


def next_bcs(today):
    """Writes docs/bcs.json: what is known about the next BCS, checked by hand in
    next_bcs.json, and the latest notices of the PSC site."""
    file = OUT / "bcs.json"
    old = json.loads(file.read_text("utf8")) if file.exists() else {"notices": []}
    found = {n["url"]: n for n in old["notices"]}
    for path in PSC_PAGES:
        found.update({n["url"]: n for n in attempt(
            "psc " + path.split("?")[0], lambda: parse_notices(fetch(PSC + path).decode("utf8")),
            [])})
    notices = sorted(found.values(), key=lambda n: n["date"], reverse=True)[:10]
    content = {"date": today, "next": json.loads((ROOT / "next_bcs.json").read_text("utf8")),
               "notices": notices}
    file.write_text(json.dumps(content, ensure_ascii=False, indent=1), "utf8", newline="\n")


# --- Output ---------------------------------------------------------------

def attempt(name, action, fallback):
    """A failing source is logged and skipped; the rest is still published."""
    try:
        result = action()
        print(f"{name}: {len(result)}")
        return result
    except Exception as error:  # noqa: BLE001 - any source fault is skipped
        print(f"::warning::{name} skipped: {type(error).__name__}: {error}")
        return fallback


def recent(limit):
    files = sorted((OUT / "daily").glob("*.json"))[-limit:]
    return [json.loads(f.read_text("utf8")) for f in files]


def validate(content):
    for item in content["news"]:
        assert item["text"] and item["area"], item
        assert item["sources"] or item["id"].startswith("by-"), item
    for item in content["history"]:
        assert item["text"] and item["topic"], item
    for item in content["opinion"]:
        assert item["title"] and item["url"].startswith("https://"), item
    for item in content["words"]:
        assert item["word"] and item["meaning"], item
    assert "_body" not in json.dumps(content)
    assert content["news"] or content["opinion"] or content["words"], "nothing collected"


def main(today):
    earlier = [d for d in recent(90) if d["date"] < today]
    used = {w["word"] for d in earlier for w in d["words"]}
    shown = {i["id"] for d in earlier[-KEEP_DAYS:] for i in d["opinion"]}
    rng = random.Random(today)
    dictionary = json.loads((ROOT / "dictionary.json").read_text("utf8"))
    yesterday = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")

    told = {i["id"] for d in earlier for i in d["news"]}
    oldest = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    news = attempt("news", lambda: news_for(yesterday), [])
    # Editors add these days or weeks later, so older dates are looked at again.
    news += [i for i in attempt("timeline", lambda: timeline(oldest, yesterday), [])
             if i["id"] not in told]
    past = attempt("history", lambda: history(today), [])
    english = attempt("opinion en", lambda: parse_feed(
        fetch("https://globalvoices.org/feed/"), "en"), [])
    bangla = attempt("opinion bn", lambda: parse_feed(
        fetch("https://bn.globalvoices.org/feed/"), "bn"), [])
    local = attempt("opinion bangladesh", lambda: parse_feed(fetch(
        "https://globalvoices.org/-/world/south-asia/bangladesh/feed/"), "en"), [])
    others = attempt("opinion conversation", lambda: parse_atom(fetch(
        "https://theconversation.com/global/articles.atom"), "The Conversation", 15), [])
    words = attempt("words en", lambda: pick_english(
        papers(ENGLISH_PAPERS) + " ".join(i["_body"] for i in english), dictionary, used, rng), [])
    words += attempt("words bn", lambda: pick_bangla(
        papers(BANGLA_PAPERS) + " ".join(i["_body"] for i in bangla), used, rng), [])
    opinion = {i["id"]: {k: v for k, v in i.items() if k != "_body"}
               for i in (*bangla, *local, *english, *others) if i["id"] not in shown}.values()
    content = {"date": today, "news": news, "history": past,
               "opinion": [i for i in opinion if i["date"] >= oldest],
               "words": words, "credits": CREDITS}
    validate(content)

    folder = OUT / "daily"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{today}.json").write_text(
        json.dumps(content, ensure_ascii=False, indent=1), "utf8", newline="\n")
    dates = sorted(f.stem for f in folder.glob("*.json"))[-KEEP_DAYS:]
    (OUT / "index.json").write_text(json.dumps({"dates": dates}), "utf8", newline="\n")
    next_bcs(today)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else datetime.now(DHAKA).strftime("%Y-%m-%d"))
