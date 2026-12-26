"""One-off: python tools_build_dictionary.py OEWN_DIR > dictionary.json

Reduces Open English WordNet 2024 to words worth learning. Needs wordfreq.
"""
import json
import re
import sys
from pathlib import Path

from wordfreq import zipf_frequency

FILES = {"noun": "noun", "verb": "verb", "adj": "adjective", "adv": "adverb"}
UNSUITABLE = re.compile(
    r"offensive|vulgar|slur|obscen|sexual|coitus|genital|prostitut|derogat|"
    r"disparag|ethnic|taxonom|genus|excret|drug", re.I)


def main(folder):
    senses, first = {}, {}
    for suffix, part in FILES.items():
        lines = (folder / f"data.{suffix}").read_bytes().splitlines(keepends=True)
        data, offset = {}, 0
        for line in lines:
            data[offset] = line.decode("utf8")
            offset += len(line)
        for line in (folder / f"index.{suffix}").read_text("utf8").splitlines():
            if line.startswith(" "):
                continue
            fields = line.split()
            word, count = fields[0], int(fields[2])
            if not re.fullmatch(r"[a-z]{6,}", word):
                continue
            senses[word] = senses.get(word, 0) + count
            record = data[int(fields[-count])]
            if count > first.get(word, (0,))[0]:
                first[word] = (count, part, record, data)
    result = {}
    for word, (_, part, record, data) in sorted(first.items()):
        # One sense only: with more, the meaning shown could be the wrong one.
        if senses[word] > 1 or not 2.7 <= zipf_frequency(word, "en") <= 3.9:
            continue
        head, gloss = record.split(" | ", 1)
        if UNSUITABLE.search(gloss):
            continue
        f = head.split()
        n = int(f[3], 16)
        raw = [re.sub(r"\(\w+\)$", "", w) for w in f[4:4 + 2 * n:2]]
        lower = [w.lower() for w in raw]
        # Skips names, which WordNet writes with a capital.
        if word not in lower or raw[lower.index(word)] != word:
            continue
        me = lower.index(word) + 1
        antonyms, p = [], 4 + 2 * n
        for i in range(int(f[p])):
            symbol, offset, _, link = f[p + 1 + 4 * i:p + 5 + 4 * i]
            if symbol == "!" and int(link[:2], 16) == me:
                target = data.get(int(offset))
                if target:
                    t = target.split()
                    antonyms.append(re.sub(r"\(\w+\)$", "", t[4 + 2 * (int(link[2:], 16) - 1)]))
        synonyms = [w.replace("_", " ") for w in raw if w.lower() != word]
        if not synonyms:
            continue
        examples = [e for e in re.findall(r'"([^"]+)"', gloss)
                    if re.search(rf"\b{word}", e, re.I)]
        result[word] = {
            "pos": part,
            "meaning": re.split(r'; "', gloss)[0].strip().rstrip(";"),
            "synonyms": synonyms[:3],
            "antonyms": [a.replace("_", " ") for a in antonyms[:2]],
            "example": examples[0] if examples else "",
        }
    print(json.dumps(result, ensure_ascii=False, indent=0))


main(Path(sys.argv[1]))
