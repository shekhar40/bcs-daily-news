import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import daily

PAGE = """<div><p><b>Law and crime</b></p><ul>
<li><a href="/wiki/X">A topic</a><ul>
<li>A court in <a href="/wiki/Dhaka">Dhaka</a> , Bangladesh gives a sample verdict today. <a class="external text" href="https://example.org/a">(Paper One)</a> <a class="external text" href="https://example.org/b">(Paper Two)</a></li>
<li>An international sample sentence that is long enough. <a class="external text" href="https://example.org/c">(Paper One)</a></li>
<li>An international sample sentence that is long enough! <a class="external text" href="https://example.org/d">(Paper Two)</a></li>
<li>A long sentence that nobody has given any source for.</li>
</ul></li></ul></div>"""

FEED = """<rss xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
<item><title>A &amp;#8216;title&amp;#8217;</title><link>https://globalvoices.org/2026/01/02/x/</link><dc:creator>Writer</dc:creator><pubDate>Fri, 02 Jan 2026 20:00:00 +0000</pubDate><content:encoded>&lt;p&gt;secret body drought&lt;/p&gt;</content:encoded></item>
<item><title>Bad</title><link>javascript:alert(1)</link></item></channel></rss>"""

DROUGHT = """==English==
===Noun===
# shortage
====Translations====
{{trans-top|shortage}}
* Bengali: {{t+|bn|খরা}}
{{trans-bottom}}
"""
FREEDOM = """==Assamese==
===Noun===
# wrong language
==Bengali==
===Noun===
{{bn-noun}}

# [[independence]], [[free|freedom]]
#: {{syn|bn|মুক্তি|স্বরাজ}}
"""


class DailyTest(unittest.TestCase):
    def test_events_are_sourced_sorted_and_deduplicated(self):
        news = daily.parse_events(PAGE, "2026-01-02")
        self.assertEqual([n["area"] for n in news], ["bangladesh", "international"])
        self.assertEqual(news[0]["text"],
                         "A court in Dhaka, Bangladesh gives a sample verdict today.")
        self.assertEqual([s["name"] for s in news[0]["sources"]], ["Paper One", "Paper Two"])
        self.assertEqual((news[0]["section"], news[0]["topic"]), ("Law and crime", "A topic"))

    def test_feed_uses_dhaka_date_and_only_https_links(self):
        items = daily.parse_feed(FEED, "en")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["date"], "2026-01-03")
        self.assertEqual(items[0]["title"], "A ‘title’")

    def test_timeline_keeps_dated_events_in_range(self):
        page = ("<ul><li>1 January – Too old, but otherwise a fine sample event.</li>"
                "<li>5 March – A sample event in <a href='/x'>Dhaka</a> with a source."
                "<sup>[1]</sup></li><li>30 February – A date that does not exist at all here.</li>"
                "<li>A bullet with no date in it whatsoever, only text.</li></ul>")
        items = daily.parse_timeline(page, "2026", "2026-02-01", "2026-03-31")
        self.assertEqual([(i["date"], i["text"]) for i in items],
                         [("2026-03-05", "A sample event in Dhaka with a source.")])

    def test_atom_gives_headlines_only(self):
        feed = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>One</title>
<link rel="alternate" href="https://example.org/1"/><published>2026-01-02T20:00:00Z</published>
<author><name>A Writer, Professor</name></author><content>secret</content></entry>
<entry><title>Bad</title><link rel="alternate" href="http://example.org/2"/></entry></feed>"""
        items = daily.parse_atom(feed, "Example", 5)
        self.assertEqual([(i["title"], i["author"], i["date"]) for i in items],
                         [("One", "A Writer", "2026-01-03")])
        self.assertNotIn("secret", json.dumps(items))

    def test_dictionary_parsing(self):
        self.assertEqual(daily.bengali_translations(DROUGHT, "noun"), ["খরা"])
        self.assertEqual(daily.bengali_translations(DROUGHT, "verb"), [])
        self.assertEqual(daily.bengali_entry(FREEDOM),
                         ("noun", "independence, freedom", ["মুক্তি", "স্বরাজ"], []))
        self.assertIsNone(daily.bengali_entry("==Bengali==\n===Noun===\n# {{alt form|bn|x}}"))

    def test_a_paper_gives_its_words_without_markup(self):
        page = ("<rss><title><![CDATA[Rising <b>drought</b>]]></title>"
                "<description>&lt;p&gt;Farmers &amp;amp; rain&lt;/p&gt;</description></rss>")
        with mock.patch.object(daily, "fetch", lambda url: page.encode()):
            self.assertEqual(daily.paper_text("x").split(),
                             ["Rising", "drought", "Farmers", "&", "rain"])

    def test_used_words_are_not_repeated(self):
        dictionary = {"drought": {"example": "", "antonyms": []}}
        for used, expected in ((set(), ["drought"]), ({"drought"}, [])):
            self.assertEqual(daily.english_words("the drought", dictionary, used,
                                                 random.Random(1)), expected)

    def test_a_failed_source_is_skipped_and_article_text_is_not_published(self):
        def fetch(url):
            if "wikipedia" in url:
                raise OSError("down")
            return FEED.encode()
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(daily, "OUT", Path(folder)), \
                mock.patch.object(daily, "fetch", fetch), \
                mock.patch.object(daily, "wiktionary", lambda titles: {}):
            daily.main("2026-01-04")
            text = (Path(folder) / "daily/2026-01-04.json").read_text("utf8")
            index = json.loads((Path(folder) / "index.json").read_text("utf8"))
        self.assertEqual(json.loads(text)["news"], [])
        self.assertTrue(json.loads(text)["opinion"])
        self.assertNotIn("secret body", text)
        self.assertEqual(index, {"dates": ["2026-01-04"]})

    def test_nothing_is_published_when_every_source_fails(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(daily, "OUT", Path(folder)), \
                mock.patch.object(daily, "fetch", side_effect=OSError("down")):
            with self.assertRaises(AssertionError):
                daily.main("2026-01-04")
            self.assertFalse((Path(folder) / "index.json").exists())


class NoticeTest(unittest.TestCase):
    ROW = """<tr class="table-tr"><!-- <td>x</td>--> <td data-column="title"> {} </td>
<td><span>২৪-১২-২০২৬</span></td><td><a href="/pages/notices/ক-1">দেখুন</a></td></tr>"""

    def test_only_bcs_notices_are_kept(self):
        page = self.ROW.format("৫২তম বি.সি.এস. বিজ্ঞপ্তি") + self.ROW.format("নিয়োগপত্র")
        self.assertEqual(daily.parse_notices(page), [{
            "title": "৫২তম বি.সি.এস. বিজ্ঞপ্তি", "date": "2026-12-24",
            "url": "https://bpsc.gov.bd/pages/notices/%E0%A6%95-1"}])

    def test_known_notices_stay_when_the_site_is_down(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(daily, "OUT", Path(folder)), \
                mock.patch.object(daily, "fetch",
                                  return_value=self.ROW.format("৫২তম বিসিএস").encode()) as fetch:
            daily.next_bcs("2026-12-24")
            fetch.side_effect = OSError("down")
            daily.next_bcs("2026-12-25")
            content = json.loads((Path(folder) / "bcs.json").read_text("utf8"))
        self.assertEqual(content["date"], "2026-12-25")
        self.assertEqual(len(content["notices"]), 1)
        self.assertGreaterEqual(content["next"]["bcs"], 52)


if __name__ == "__main__":
    unittest.main()
