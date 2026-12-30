"""Developer tool: builds the offline dictionary from WordNet (Princeton licence), CMUdict (BSD/ISC) and cefrpy (MIT).

Usage: python tools/build_dictionary.py <wordnet dict folder> <cmu index.js>
"""
import re
import sqlite3
import sys
from pathlib import Path

from cefrpy import CEFRAnalyzer, CEFRLevel, POSTag

OUT = Path(__file__).resolve().parents[1] / "backend" / "app" / "content" / "dictionary.sqlite"
POS = {"noun": "noun", "verb": "verb", "adj": "adjective", "adv": "adverb"}
ARPA = {"AA": "ɑː", "AE": "æ", "AH": "ʌ", "AO": "ɔː", "AW": "aʊ", "AY": "aɪ", "B": "b", "CH": "tʃ", "D": "d", "DH": "ð", "EH": "e",
        "ER": "ɜːr", "EY": "eɪ", "F": "f", "G": "ɡ", "HH": "h", "IH": "ɪ", "IY": "iː", "JH": "dʒ", "K": "k", "L": "l", "M": "m", "N": "n",
        "NG": "ŋ", "OW": "oʊ", "OY": "ɔɪ", "P": "p", "R": "r", "S": "s", "SH": "ʃ", "T": "t", "TH": "θ", "UH": "ʊ", "UW": "uː", "V": "v",
        "W": "w", "Y": "j", "Z": "z", "ZH": "ʒ"}
ONSETS = {"b l", "b r", "d r", "f l", "f r", "ɡ l", "ɡ r", "k l", "k r", "k w", "p l", "p r", "s k", "s l", "s m", "s n", "s p", "s t", "s w",
          "t r", "t w", "θ r", "ʃ r", "s t r", "s p r", "s k r", "s p l", "s k w", "p j", "b j", "f j", "k j", "m j", "h j", "v j"}


def ipa(arpabet: str) -> str:
    """ARPAbet to IPA (General American) with the stress mark placed before the syllable onset."""
    phones = [(ARPA[re.sub(r"\d", "", p)], p[-1] if p[-1].isdigit() else "") for p in arpabet.split()]
    phones = [("ə" if s == "ʌ" and stress == "0" else "ər" if s == "ɜːr" and stress == "0" else s, stress) for s, stress in phones]
    if sum(1 for _, stress in phones if stress) < 2:
        return "/" + "".join(s for s, _ in phones) + "/"
    out: list[str] = []
    for sound, stress in phones:
        if stress in ("1", "2"):
            i = len(out)
            start = i
            while start > 0 and not out[start - 1].startswith("#"):
                candidate = " ".join(out[start - 1:i])
                if start == i or candidate in ONSETS:
                    start -= 1
                else:
                    break
            out[start:start] = ["#ˈ" if stress == "1" else "#ˌ"]
        out.append("#" + sound if stress else sound)
    return "/" + "".join(x.lstrip("#") for x in out) + "/"


def main():
    wn, cmu_path = Path(sys.argv[1]), Path(sys.argv[2])
    pron = {}
    for word, value in re.findall(r'^\s*(?:"([^"]+)"|([a-z]+)|\'[^\']*\')\s*:\s*[\'"]([A-Z0-9 ]+)[\'"]', cmu_path.read_text(), re.M) and [
            (m[0] or m[1], m[2]) for m in re.findall(r'^\s*(?:["\']([^"\']+)["\']|([a-z]+))\s*:\s*[\'"]([A-Z0-9 ]+)[\'"]', cmu_path.read_text(), re.M)]:
        if re.fullmatch(r"[a-z'-]+", word):
            pron[word] = ipa(value)
    print("pronunciations", len(pron), pron.get("education"), pron.get("environment"), pron.get("photography"), pron.get("strength"))
    analyzer, rows, cefr = CEFRAnalyzer(), [], {}
    for short, pos in POS.items():
        data = {}
        for line in (wn / f"data.{short}").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("  "):
                continue
            head, _, gloss = line.partition(" | ")
            f = head.split()
            count = int(f[3], 16)
            words = [re.sub(r"\(.*?\)$", "", w).replace("_", " ") for w in f[4:4 + 2 * count:2]]
            pointers, at = [], 4 + 2 * count
            for _ in range(int(f[at])):
                symbol, offset, ptype, st = f[at + 1:at + 5]
                pointers.append((symbol, offset, ptype, st))
                at += 4
            data[f[0]] = (words, pointers, gloss.strip())
        for line in (wn / f"index.{short}").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("  "):
                continue
            f = line.split()
            lemma, senses = f[0].replace("_", " "), int(f[2])
            tagged = int(f[5 + int(f[3])]) if f[5 + int(f[3])].isdigit() else 0
            offsets = f[-senses:]
            if not re.fullmatch(r"[a-z' -]+", lemma) or len(lemma) < 2:
                continue
            multi = " " in lemma or "-" in lemma
            if (multi and tagged == 0) or (not multi and lemma not in pron and tagged == 0):
                continue
            for rank, offset in enumerate(offsets[:3]):
                words, pointers, gloss = data[offset]
                parts = re.split(r';\s*(?=")', gloss)
                example = next((p.strip('" ') for p in parts[1:] if p.startswith('"')), "")
                synonyms = [w for w in words if w.lower() != lemma][:5]
                index = [w.lower() for w in words].index(lemma) + 1 if lemma in [w.lower() for w in words] else 0
                antonyms = []
                for symbol, target, _, st in pointers:
                    if symbol == "!" and int(st[:2], 16) == index and target in data:
                        antonyms.append(data[target][0][int(st[2:], 16) - 1])
                rows.append((lemma, pos, rank, parts[0].strip(), example, "; ".join(synonyms), "; ".join(antonyms)))
    lemmas = {r[0] for r in rows} | set(pron)
    for word in lemmas:
        if " " in word:
            continue
        level = analyzer.get_average_word_level_CEFR(word)
        if level is not None:
            cefr[word] = str(level)
    OUT.unlink(missing_ok=True)
    db = sqlite3.connect(OUT)
    db.executescript("""
        CREATE TABLE sense(word TEXT, pos TEXT, rank INTEGER, definition TEXT, example TEXT, synonyms TEXT, antonyms TEXT);
        CREATE TABLE word(word TEXT PRIMARY KEY, ipa TEXT, cefr TEXT) WITHOUT ROWID;
    """)
    db.executemany("INSERT INTO sense VALUES (?,?,?,?,?,?,?)", rows)
    db.executemany("INSERT INTO word VALUES (?,?,?)", [(w, pron.get(w, ""), cefr.get(w, "")) for w in sorted(set(pron) | set(cefr))])
    db.execute("CREATE INDEX ix_sense_word ON sense(word)")
    db.commit()
    db.execute("VACUUM")
    print("senses", len(rows), "words", len(lemmas), "cefr", len(cefr), "size MB", OUT.stat().st_size / 1e6)


if __name__ == "__main__":
    main()
