# BCS daily content

Builds a small daily study file for the BCS Preparation app: news with links to
the original reports, opinion headlines, and new words. It runs every morning.

- `docs/index.json` lists the available dates.
- `docs/daily/YYYY-MM-DD.json` holds one day.
- `docs/bcs.json` holds what is known about the next BCS. `next_bcs.json` is
  edited by hand from a named source; titles and links of notices come from the
  [PSC website](https://bpsc.gov.bd/), at most two requests a day.

Not affiliated with the Bangladesh Public Service Commission.

## Sources and licences

Only sources that allow republishing are used.

| Source | Used for | Licence |
|---|---|---|
| [Wikipedia, Portal:Current events](https://en.wikipedia.org/wiki/Portal:Current_events) | News | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| Wikipedia, [year in Bangladesh](https://en.wikipedia.org/wiki/2026_in_Bangladesh) and [selected anniversaries](https://en.wikipedia.org/wiki/Wikipedia:Selected_anniversaries) | News and history | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [The Conversation](https://theconversation.com/) | Opinion headlines and links | [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/) |
| [Global Voices](https://globalvoices.org/) | Opinion headlines and links | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| [Open English WordNet 2024](https://en-word.net/) | English words (`dictionary.json`) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [Wiktionary](https://en.wiktionary.org/) | Bangla words and translations | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |

Open English WordNet is derived from Princeton WordNet (© Princeton University).
`dictionary.json` was filtered by word frequency with
[wordfreq](https://github.com/rspeer/wordfreq).

The files in `docs/daily` are shared under CC BY-SA 4.0. Items are shortened and
sorted; citations are kept as links.

The public feeds of Dhaka Tribune and The Daily Star and the news site map of
Samakal are read once a day, in memory, only to see which words they use. No
headline or text of theirs is stored or published; the meanings come from the
dictionaries above. Other papers are not read where their terms or robots.txt
do not allow it.
Report a problem by opening an issue.
