"""Read-only access to the bundled offline dictionary (WordNet, CMUdict and CEFR levels)."""
from __future__ import annotations

import re
import sqlite3
import threading
from functools import lru_cache

from ..config import CONTENT_DIR

_local = threading.local()


def _db() -> sqlite3.Connection:
    if not hasattr(_local, "db"):
        _local.db = sqlite3.connect(f"{(CONTENT_DIR / 'dictionary.sqlite').as_uri()}?mode=ro", uri=True)
    return _local.db


@lru_cache(maxsize=20000)
def _word(word: str) -> tuple[str, str] | None:
    return _db().execute("SELECT ipa, cefr FROM word WHERE word = ?", (word,)).fetchone()


def pronunciation(word: str) -> str:
    row = _word(word.lower())
    return row[0] if row else ""


def cefr(word: str) -> str:
    row = _word(word.lower())
    return row[1] if row else ""


@lru_cache(maxsize=20000)
def is_lemma(word: str) -> bool:
    return _db().execute("SELECT 1 FROM sense WHERE word = ? LIMIT 1", (word.lower(),)).fetchone() is not None


def variants(word: str) -> list[str]:
    """Likely base forms and the American spelling of British forms, most specific first."""
    w = word.lower().replace("’", "'")
    forms = [w]
    for pattern, replacement in ((r"'s$", ""), (r"ies$", "y"), (r"(ss|sh|ch|x|z)es$", r"\1"), (r"s$", ""), (r"ses$", "s"), (r"ied$", "y"), (r"(.)\1ed$", r"\1"),
                                 (r"ed$", "e"), (r"ed$", ""), (r"(.)\1ing$", r"\1"), (r"ing$", "e"), (r"ing$", ""), (r"ier$", "y"), (r"iest$", "y"),
                                 (r"er$", ""), (r"est$", ""), (r"ly$", "")):
        if re.search(pattern, w) and len(w) > 3:
            forms.append(re.sub(pattern, replacement, w))
    for form in list(forms):
        for a, b in (("isation", "ization"), ("ise", "ize"), ("ising", "izing"), ("yse", "yze"), ("our", "or"), ("tre", "ter"), ("ence", "ense"),
                     ("ogue", "og"), ("lled", "led"), ("lling", "ling"), ("programme", "program")):
            if a in form:
                forms.append(form.replace(a, b))
    return list(dict.fromkeys(f for f in forms if len(f) > 1))


NOT_INFLECTED = {"evening", "wedding", "willing", "news", "goods", "clothes", "means", "always", "perhaps", "sometimes", "afterwards", "besides", "species", "series"}


def base_form(word: str) -> str:
    """The word that an inflected form belongs to: “studies” > “study”, “cooking” > “cook”, “caring” > “care”; otherwise the word itself."""
    if len(word) < 4 or word in NOT_INFLECTED or re.search(r"(ss|us|is|ics|(^|[^rt])eed)$", word):
        return word
    if match := re.fullmatch(r"(.*[aeiouy].*)(ed|ing)", word):
        stem = match[1]
        whole = [stem, *([stem[:-1]] if stem[-1] == stem[-2:-1] else [])]
        # one vowel and one consonant would be doubled (“planning”), so a single consonant points to a silent e (“caring”)
        silent_e = re.search(r"(^|[^aeiou])[aeiouy][^aeiouwxy]$", stem)
        options = [stem + "e", *whole] if silent_e else [*whole, stem + "e"]
        if word.endswith("ied"):
            options = [word[:-3] + "y", word[:-1]]
    elif re.search(r"(ier|iest)$", word):
        options = [re.sub(r"(ier|iest)$", "y", word)]
    elif word.endswith("ies"):
        options = [word[:-3] + "y", word[:-1]]
    elif word.endswith("s"):
        options = [word[:-1], *([word[:-2]] if re.search(r"(s|sh|ch|x|z|o)es$", word) else [])]
    else:
        return word
    own, order = cefr(word), " A1 A2 B1 B2 C1 C2"
    for option in options:
        level = cefr(option)
        if is_lemma(option) and level and not (own and order.index(level) - order.index(own) > 6):  # “morning” is not a form of the rare “morn”
            return option
    return word


def is_known(word: str) -> bool:
    return any(_word(v) is not None or is_lemma(v) for v in variants(word))


def _shows(word: str, example: str) -> bool:
    """Some source examples illustrate a synonym instead of the word itself."""
    stem = word[: max(3, len(word) - 2)] if " " not in word else word.split()[0]
    return stem in example.lower() or any(word in variants(w) for w in re.findall(r"[a-z'-]+", example.lower()))


def lookup(term: str) -> dict | None:
    """Definition card for a word or phrase; inflected forms resolve to their base form."""
    term = re.sub(r"\s+", " ", term.strip().lower().replace("’", "'"))
    if not term or len(term) > 80:
        return None
    for form in variants(term):
        senses = _db().execute(
            "SELECT pos, definition, example, synonyms, antonyms FROM sense WHERE word = ? ORDER BY rowid LIMIT 12", (form,)).fetchall()
        if senses:
            info = _word(form) or _word(term) or ("", "")
            return {
                "word": form, "ipa": info[0], "cefr": info[1],
                "senses": [{"part_of_speech": pos, "definition": definition, "example": example if _shows(form, example) else "",
                            "synonyms": [s for s in synonyms.split("; ") if s], "antonyms": [a for a in antonyms.split("; ") if a]}
                           for pos, definition, example, synonyms, antonyms in senses],
            }
    info = _word(term)
    return {"word": term, "ipa": info[0], "cefr": info[1], "senses": []} if info else None
