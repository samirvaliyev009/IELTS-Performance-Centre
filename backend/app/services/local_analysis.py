"""Offline assessment of speaking transcripts and essays.

These are rule-based estimates: they measure what can be measured (accuracy of common patterns, variety, length,
organisation) and are capped at band 7.0 because ideas, precision of meaning and naturalness need a human or AI reader."""
from __future__ import annotations

import re
import threading
from collections import Counter
from functools import lru_cache

from . import dictionary, grammar_rules
from .scoring import mean_criteria, round_down
from .wording import plural

VERSION = "local-1.0"
CAP = 7.0
STOP = set("""a about above after again against all also although always am an and another any anybody anyone anything are around as at away back be
because been before being below between both but by can cannot could did do does doing done down during each either else enough even ever every
everybody everyone everything few first for from further get gets getting go goes going gone got had has have having he her here hers herself him
himself his how however i if in instead into is it its itself just last least less let like lot lots made make makes making many may maybe me
might mine more most much must my myself near need never next no nobody none nor not nothing now of off often on once one ones only onto or other
others our ours ourselves out over own per perhaps quite rather really same say says see seem seems shall she should since so some somebody
someone something sometimes still such take than that the their theirs them themselves then there therefore these they thing things think this
those though through thus to together too two under until up upon us use used very want was way ways we well were what when where whether which
while who whole whom whose why will with within without would yes yet you your yours yourself people time year years day days three four five
don't doesn't didn't can't won't isn't aren't wasn't weren't i'm it's that's there's they're we're you're i've i'd i'll""".split())
LINKERS = {
    "addition": ["also", "moreover", "furthermore", "in addition", "besides", "as well as", "what is more", "not only"],
    "contrast": ["however", "although", "though", "even though", "but", "whereas", "while", "nevertheless", "on the other hand", "despite", "in spite of", "yet", "by contrast", "in contrast", "having said that"],
    "cause and result": ["because", "since", "so", "therefore", "as a result", "consequently", "thus", "due to", "owing to", "this means", "which means", "so that", "hence"],
    "example": ["for example", "for instance", "such as", "particularly", "in particular", "especially", "to illustrate", "like"],
    "sequence": ["first", "firstly", "to begin with", "secondly", "finally", "then", "after that", "eventually", "in the end", "initially", "at first"],
    "conclusion": ["in conclusion", "to conclude", "overall", "in short", "to sum up", "all in all", "on balance"],
    "condition": ["if", "unless", "provided that", "as long as", "otherwise"],
}
STRUCTURES = {
    "relative clauses": r"\b(?:who|whose|whom|where|which)\b(?!\s*\?)|\b\w+s? that (?:is|are|was|were|has|have|can|I|we|they|he|she|people|makes?|\w+ed)\b",
    "conditionals": r"\b(?:if|unless|provided that|as long as|otherwise)\b",
    "contrast and concession clauses": r"\b(?:although|even though|whereas|while|despite|in spite of)\b",
    "reason and purpose clauses": r"\b(?:because|since|so that|in order to|so as to)\b",
    "passive voice": r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?(?:\w{3,}ed|given|taken|made|seen|known|built|written|shown|held|driven|found|taught|spent|sold|brought|put|chosen|grown|felt)\b",
    "perfect tenses": r"\b(?:have|has|had|'ve)\s+(?:\w+ly\s+|always\s+|never\s+|ever\s+|just\s+|already\s+|recently\s+)?(?:been|\w{2,}ed|gone|made|taken|seen|known|become|grown|given|found|had|come|done|got|led|met|risen|fallen)\b",
    "modal verbs": r"\b(?:could|would|might|may|should|must|ought to)\b",
    "participle phrases": r"(?:^|[.!?,;]\s+)(?:\w+ing|having \w+|compared|given|based|faced)\b[^.!?,;]{3,60}[,.]",
    "noun clauses": r"\b(?:what|whether|how)\s+(?:I|we|you|they|it|people|the|is|to|many|much)\b|\b(?:think|believe|argue|feel|suggest|means?|shows?|said|says|claim) (?:that )(?:\w+)",
    "comparison": r"\b(?:more|less)\s+\w+(?:\s+\w+)?\s+than\b|\bas \w+ as\b|\b\w{2,}er than\b|\bthe (?:most|least) \w+|\bthe more\b[^.]{3,60}\bthe (?:more|less|better)\b",
    "emphasis and inversion": r"\b(?:not only|rarely|seldom|never before|no sooner|only when|only by|it is .{3,40} that|what \w+ .{2,40} is)\b",
}
COMPLEX_MARK = re.compile(r"\b(?:who|which|whose|where|because|although|though|while|whereas|if|unless|since|so that|even though|when|until|whether|before|after|that)\b", re.I)
OVERUSED = {
    "good": ["beneficial", "valuable", "worthwhile", "first-rate"], "bad": ["harmful", "detrimental", "poor", "damaging"],
    "big": ["substantial", "considerable", "sizeable"], "small": ["modest", "slight", "minor"], "nice": ["pleasant", "delightful", "charming"],
    "important": ["crucial", "vital", "essential", "significant"], "interesting": ["fascinating", "absorbing", "thought-provoking"],
    "beautiful": ["stunning", "picturesque", "striking"], "happy": ["delighted", "content", "thrilled"], "sad": ["upset", "downhearted", "disheartened"],
    "difficult": ["challenging", "demanding", "tricky"], "easy": ["straightforward", "effortless", "manageable"],
    "problem": ["issue", "challenge", "difficulty", "drawback"], "help": ["assist", "support", "enable"], "get": ["obtain", "receive", "gain"],
    "show": ["demonstrate", "illustrate", "indicate"], "increase": ["rise", "grow", "climb"], "many": ["numerous", "a wide range of", "plenty of"],
    "very": ["extremely", "remarkably", "particularly"], "really": ["genuinely", "truly"], "thing": ["aspect", "factor", "feature"],
    "stuff": ["items", "belongings", "material"], "always": ["constantly", "invariably"],
    "like": ["enjoy", "be fond of", "be keen on"], "think": ["believe", "reckon", "feel"], "people": ["individuals", "residents", "the public"],
}
PHRASE_UPGRADES = {
    "very good": "excellent / outstanding", "very bad": "terrible / dreadful", "very big": "enormous / vast", "very small": "tiny / minute",
    "very important": "crucial / vital", "very tired": "exhausted / worn out", "very happy": "thrilled / over the moon (informal)", "very beautiful": "stunning / breathtaking",
    "very interesting": "fascinating / gripping", "very difficult": "extremely challenging / demanding", "very expensive": "costly / prohibitively expensive",
    "very cold": "freezing", "very hot": "boiling / sweltering", "very old": "ancient / elderly (people)", "very nice": "lovely / delightful",
    "a lot of": "a great deal of (uncountable) / a large number of (countable)", "in my free time": "when I have some time to myself / in my spare time",
    "last but not least": "finally", "nowadays, it is a well-known fact": "it is widely accepted", "since the dawn of time": "for centuries",
    "every coin has two sides": "there are arguments on both sides", "with the development of": "as … has developed", "hot potato": "controversial issue",
}
FILLER = re.compile(r"\b(um+|uh+|er+|erm+|ah+|hmm+|you know|i mean|kind of|sort of|actually|basically|literally|well|like(?=,))\b", re.I)
ABSOLUTE = re.compile(r"\b(everyone (?:knows|agrees|thinks|believes)|nobody (?:can|will|wants)|all people|always leads?|never works?|it is (?:a )?well[- ]known|"
                      r"undoubtedly|without (?:any )?doubt|definitely|certainly will|the only (?:way|solution)|100 ?(?:%|percent)|completely useless|no one can deny)\b", re.I)
SUPPORT = re.compile(r"\b(for example|for instance|such as|because|since|as a result|this means|which means|therefore|consequently|in my (?:country|city)|"
                     r"studies|research|survey|a case in point|if|when|by \w+ing|so|thus|this is because|the reason|which|although|otherwise|unless|compared)\b", re.I)
POSITION = re.compile(r"\b(i (?:am )?(?:firmly |strongly |fully |completely |partly |largely |personally )*(?:believe|agree|disagree|think|feel|argue|consider|would argue|would say|accept|support)|in my (?:opinion|view)|"
                      r"my (?:own )?(?:view|opinion|position) is|this essay (?:will|argues|agrees|disagrees)|from my (?:point of view|perspective)|i am (?:convinced|of the opinion)|outweigh(?:s|ed)?|to my mind|on balance|i (?:am|would be) in favour|as i see it)\b", re.I)
OVERVIEW = re.compile(r"\b(overall|in general|generally|it is (?:clear|noticeable|evident|apparent)|to sum up|in summary|the most (?:striking|noticeable|obvious)|what stands out|broadly)\b", re.I)
CONCLUSION = re.compile(r"\b(in conclusion|to conclude|to sum up|in summary|overall|on balance|in short|all things considered|to summarise|ultimately)\b", re.I)
INFORMAL = re.compile(r"\b(kids|gonna|wanna|gotta|stuff|cool|awesome|guys|loads of|a bit|okay|ok|yeah|tons of|crazy|super)\b", re.I)
CONTRACTION = re.compile(r"\b\w+(?:n['’]t|['’](?:re|ve|ll|d|m))\b|\b(?:it|that|there|he|she|what)['’]s\b", re.I)


def words_of(text: str) -> list[str]:
    return re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", text)


def count_words(text: str) -> int:
    """Counts like an examiner: whitespace-separated tokens containing a letter or digit."""
    return sum(1 for token in text.split() if re.search(r"\w", token))


def sentences_of(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if re.search(r"\w", s)]


def paragraphs_of(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]


_spell_lock = threading.Lock()


@lru_cache(maxsize=1)
def _speller():
    from spellchecker import SpellChecker
    return SpellChecker(distance=2)


@lru_cache(maxsize=5000)
def _suggest(word: str) -> str | None:
    with _spell_lock:
        return _speller().correction(word)


def spelling_errors(text: str) -> list[dict]:
    found, seen = [], set()
    for m in re.finditer(r"(?<![\w@./'-])[A-Za-z]{3,}(?:['’][a-z]+)?(?![\w@/-])", text):
        word = m[0]
        if word.isupper() or word.lower() in seen or re.search(r"['’](?!s$)", word):
            continue
        sentence_start = not text[: m.start()].strip() or text[: m.start()].rstrip()[-1] in ".!?\n"
        if word[0].isupper() and not sentence_start:  # names of people, places and brands
            continue
        base = re.sub(r"['’].*$", "", word.lower())
        if dictionary.is_known(base) or any(base == u for u in ("ok", "wifi", "covid", "selfie", "blog", "vlog", "smartphone", "smartphones", "app", "apps", "online")):
            continue
        with _spell_lock:
            known = bool(_speller().known([v for v in dictionary.variants(base)]))
        if known:
            continue
        seen.add(word.lower())
        suggestion = _suggest(base)
        if suggestion and suggestion != base:
            fixed = suggestion.capitalize() if word[0].isupper() else suggestion
            found.append({"start": m.start(), "end": m.end(), "original": word, "corrected": fixed, "category": "Spelling",
                          "explanation": f"Check the spelling: “{fixed}” is the closest dictionary word."})
    return found


def _band(value: float, steps: list[tuple[float, float]], floor: float) -> float:
    return next((band for minimum, band in steps if value >= minimum), floor)


def _linkers(text: str) -> dict[str, list[str]]:
    lowered = " " + text.lower().replace("’", "'") + " "
    return {kind: used for kind, items in LINKERS.items() if (used := [x for x in items if re.search(rf"\b{re.escape(x)}\b", lowered)])}


def vocabulary_profile(text: str, prompt: str = "") -> dict:
    tokens = [w.lower().replace("’", "'") for w in words_of(text)]
    content = [w for w in tokens if w not in STOP and len(w) > 2]
    levels: Counter[str] = Counter()
    advanced: list[str] = []
    for word in content:
        level = dictionary.cefr(word) or next((dictionary.cefr(v) for v in dictionary.variants(word)[1:] if dictionary.cefr(v)), "")
        if level in ("C1", "C2") and not any(dictionary.is_lemma(v) for v in dictionary.variants(word)):
            level = ""
        if level:
            levels[level] += 1
        if level in ("B2", "C1", "C2") and word not in advanced:
            advanced.append(word)
    window = 50
    if len(tokens) <= window:
        variety = len(set(tokens)) / max(len(tokens), 1) * (0.9 if len(tokens) < 30 else 1)
    else:
        variety = sum(len(set(tokens[i:i + window])) / window for i in range(len(tokens) - window + 1)) / (len(tokens) - window + 1)
    prompt_words = {v for w in words_of(prompt) for v in dictionary.variants(w)}
    families: dict[str, Counter[str]] = {}
    for word in content:
        base = dictionary.base_form(word)
        families.setdefault(base, Counter())[word] += 1
    limit = max(4, round(len(tokens) / 70) + 1)
    repeated = []
    for base, forms in families.items():
        total = sum(forms.values())
        if total >= limit or (base in OVERUSED and total >= 3):
            alternatives = OVERUSED.get(base) or []
            if not alternatives and (card := dictionary.lookup(base)) and card["senses"]:
                alternatives = [s for s in card["senses"][0]["synonyms"] if dictionary.cefr(s) in ("A2", "B1", "B2", "C1") and s[:4] != base[:4]][:3]
            repeated.append({"word": base, "count": total, "alternatives": alternatives, "in_question": base in prompt_words})
    repeated.sort(key=lambda r: -r["count"])
    lowered = text.lower()
    weak = [{"phrase": phrase, "alternatives": better.split(" / ")} for phrase, better in PHRASE_UPGRADES.items() if re.search(rf"\b{re.escape(phrase)}\b", lowered)]
    total_levels = sum(levels.values()) or 1
    return {"levels": {k: levels[k] for k in ("A1", "A2", "B1", "B2", "C1", "C2")}, "advanced_words": advanced[:25],
            "advanced_share": round(sum(levels[k] for k in ("B2", "C1", "C2")) / total_levels, 3), "variety": round(variety, 3),
            "repeated": repeated[:8], "weak_phrases": weak[:8], "content_words": len(content)}


def structures(text: str) -> dict[str, int]:
    return {name: count for name, pattern in STRUCTURES.items() if (count := len(re.findall(pattern, text, re.I)))}


def _grammar(text: str, errors: list[dict], words: int, spoken: bool) -> tuple[float, str, str, dict]:
    grammar_errors = [e for e in errors if e["category"] not in ("Spelling", "Word choice")]
    density = len(grammar_errors) * 100 / max(words, 40)
    used = structures(text)
    sents = sentences_of(text)
    complex_share = sum(1 for s in sents if COMPLEX_MARK.search(s)) / max(len(sents), 1) if not (spoken and len(sents) <= 1) else 0.5
    accuracy = 7.0 if density <= 0.5 else 6.5 if density <= 1.3 else 6.0 if density <= 2.5 else 5.5 if density <= 4 else 5.0 if density <= 6.5 else 4.5 if density <= 10 else 4.0
    # a two-sentence answer cannot show six structures, so the expectation grows with length
    variety = _band(len(used) * min(2.0, max(1.0, 80 / max(words, 1))), [(6, 7.0), (5, 6.5), (4, 6.0), (3, 5.5), (2, 5.0)], 4.5)
    if words >= 60 and complex_share < 0.25:
        variety = min(variety, 5.5)
    band = min(round_down((accuracy + variety) / 2), accuracy + 0.5, CAP)
    reason = f"{plural(len(grammar_errors), 'likely grammar error').capitalize()} found ({density:.1f} per 100 words) and {plural(len(used), 'type')} of complex structure used."
    missing = [n for n in ("relative clauses", "conditionals", "contrast and concession clauses", "passive voice", "perfect tenses") if n not in used]
    improve = "Correct the marked errors first, then rewrite the sentences from memory." if density > 2.5 else \
        f"Widen your range: try {missing[0]} in the next answer." if missing else "Keep the accuracy while making longer sentences easy to follow."
    return band, reason, improve, {"error_density": round(density, 2), "structures": used, "complex_share": round(complex_share, 2)}


def _lexis(profile: dict, errors: list[dict], words: int) -> tuple[float, str, str]:
    slips = [e for e in errors if e["category"] in ("Spelling", "Word choice")]
    density = len(slips) * 100 / max(words, 40)
    share, variety = profile["advanced_share"], profile["variety"]
    range_band = _band(share, [(0.24, 7.0), (0.17, 6.5), (0.12, 6.0), (0.07, 5.5)], 5.0)
    flexible = _band(variety, [(0.78, 7.0), (0.74, 6.5), (0.69, 6.0), (0.63, 5.5)], 5.0)
    precision = 7.0 if density <= 0.6 else 6.5 if density <= 1.2 else 6.0 if density <= 2.2 else 5.5 if density <= 3.5 else 5.0 if density <= 6 else 4.5
    own = [r for r in profile["repeated"] if not r["in_question"]]
    band = (range_band + flexible + precision) / 3
    if len(own) >= 4:
        band -= 0.5
    band = max(4.0, min(round_down(band), precision + 0.5, CAP))
    reason = f"About {share:.0%} of your content words are B2 or higher; {plural(len(slips), 'spelling or word-choice problem')} found."
    if share > 0.45:
        band = min(band, 6.0)
        reason += " Very dense advanced vocabulary often sounds unnatural, so it does not raise the score here."
    if own:
        improve = "Vary the words you repeat most: " + ", ".join(f"“{r['word']}” ({r['count']}×)" for r in own[:3]) + "."
    elif slips:
        improve = "Learn the corrected words as whole phrases, not as single words."
    elif share < 0.12:
        improve = "Use more topic-specific words and collocations. The cue-card and topic vocabulary lists are a good source."
    else:
        improve = "Aim for precise collocations rather than rarer words."
    return band, reason, improve


def _finish(criteria: dict, errors: list[dict], text: str, profile: dict, extra: dict) -> dict:
    overall = mean_criteria([c["band"] for c in criteria.values()])
    corrected = grammar_rules.apply_corrections(text, errors)
    scored = {k: c for k, c in criteria.items() if c["band"] is not None}
    ranked = sorted(scored.items(), key=lambda kv: kv[1]["band"])
    recommendations = [c["improve"] for _, c in ranked if c.get("improve")][:4]
    categories = Counter(e["category"] for e in errors)
    for category, count in categories.most_common(2):
        if grammar_rules.CATEGORIES.get(category):
            recommendations.append(f"Practise “{category}” in the Grammar section: {plural(count, 'error')} in this answer.")
    return {"criteria": criteria, "overall": overall, "errors": [{k: e[k] for k in ("original", "corrected", "category", "explanation")} for e in errors],
            "corrected_text": corrected, "improved_version": "", "vocabulary": profile, "recommendations": list(dict.fromkeys(recommendations)),
            "confidence": "low", "method": "local", "version": VERSION, **extra}


def _errors(text: str, spoken: bool) -> list[dict]:
    found = grammar_rules.check(text, spoken=spoken)
    if not spoken:
        taken = [(f["start"], f["end"]) for f in found]
        found += [s for s in spelling_errors(text) if not any(a < s["end"] and s["start"] < b for a, b in taken)]
    return sorted(found, key=lambda f: f["start"])


# --------------------------------------------------------------- speaking
def speech_statistics(text: str, duration: float, metrics: dict | None) -> dict:
    tokens = words_of(text)
    fillers = Counter(re.sub(r"(.)\1{2,}", r"\1\1", m[0].lower()) for m in FILLER.finditer(text))
    data = {"words": len(tokens), "duration_seconds": round(duration, 1), "words_per_minute": round(len(tokens) * 60 / duration) if duration >= 3 and tokens else None,
            "fillers": dict(fillers.most_common(8)), "filler_total": sum(fillers.values()),
            "self_corrections": len(re.findall(r"\b(\w+)\s+\1\b", text, re.I))}
    for key in ("pause_count", "long_pause_count", "longest_pause", "silence_ratio", "mean_pause"):
        if metrics and metrics.get(key) is not None:
            data[key] = metrics[key]
    return data


def assess_speaking(items: list[dict]) -> dict:
    """items: [{part, question, transcript, duration, metrics}] - one answer, or every answer of a speaking test."""
    text = "\n".join(i["transcript"].strip() for i in items if i["transcript"].strip())
    words = count_words(text)
    recorded = [i for i in items if i.get("duration")]
    duration = sum(i["duration"] for i in recorded)
    metrics: dict = {}
    if recorded and all((i.get("metrics") or {}).get("silence_ratio") is not None for i in recorded):
        parts = [i["metrics"] for i in recorded]
        metrics = {"pause_count": sum(p.get("pause_count", 0) for p in parts), "long_pause_count": sum(p.get("long_pause_count", 0) for p in parts),
                   "longest_pause": max(p.get("longest_pause", 0) for p in parts),
                   "silence_ratio": round(sum(p["silence_ratio"] * i["duration"] for p, i in zip(parts, recorded)) / duration, 3)}
    errors = _errors(text, spoken=True)
    profile = vocabulary_profile(text, " ".join(i["question"] for i in items))
    stats = speech_statistics(text, duration if len(recorded) == len(items) else 0, metrics)
    linkers = _linkers(text)
    part = items[0]["part"]
    target = sum({1: 35, 2: 200, 3: 80}[i["part"]] for i in items)
    fullness = words / target
    not_assessed = [{"criterion": "pronunciation", "reason": "Pronunciation cannot be judged from a transcript. Listen to your recording, use the Pronunciation Lab, "
                     "or connect a speech model in Settings to have the audio itself analysed."}]

    # nobody speaks this fast: the transcript holds more text than the recording
    mismatch = len(recorded) == len(items) and (stats["words_per_minute"] or 0) > 280
    if len(recorded) == len(items) and stats["words_per_minute"] and not mismatch:
        wpm = stats["words_per_minute"]
        speed = 7.0 if 115 <= wpm <= 185 else 6.5 if 100 <= wpm <= 205 else 6.0 if 85 <= wpm <= 220 else 5.0 if wpm >= 65 else 4.5
        hesitation = 7.0
        if metrics:
            long_rate = metrics["long_pause_count"] * 60 / duration
            hesitation = _band(-(long_rate + max(0, metrics["silence_ratio"] - 0.25) * 10), [(-1.5, 7.0), (-3, 6.5), (-5, 6.0), (-8, 5.0)], 4.5)
        filler_rate = stats["filler_total"] * 100 / max(words, 1)
        filler_band = 7.0 if filler_rate <= 2.5 else 6.5 if filler_rate <= 4 else 6.0 if filler_rate <= 6 else 5.5
        linking = 7.0 if len(linkers) >= 4 else 6.5 if len(linkers) == 3 else 6.0 if len(linkers) == 2 else 5.0
        band = round_down((speed + hesitation + filler_band + linking) / 4)
        length_cap = _band(fullness, [(0.75, CAP), (0.55, 6.5), (0.4, 6.0), (0.25, 5.0)], 4.5)
        fluency = min(band, length_cap, CAP)
        reason = f"{wpm} words per minute, {plural(stats['filler_total'], 'filler')}" + (f", {plural(metrics['long_pause_count'], 'pause')} longer than one second" if metrics else "") + f", {plural(len(linkers), 'type')} of linking."
        improve = ("Extend your answers: add a reason, an example or a contrast." if length_cap < 6.5 else
                   "Replace fillers with a short silent pause or a phrase such as “let me think for a second”." if filler_band < 6.5 else
                   "Plan two or three key ideas first; most long pauses come from searching for ideas." if hesitation < 6.5 else
                   "Slow down slightly at the ends of ideas so that your structure is clear." if stats["words_per_minute"] > 185 else
                   "Use a wider range of natural linking: “having said that”, “which means that”, “the thing is”.")
        fluency_item = {"band": fluency, "reason": reason, "improve": improve}
    elif mismatch:
        stats["words_per_minute"] = None
        reason = f"The transcript has {words} words for a recording of {round(duration)} seconds, so the speed cannot be measured. Correct the transcript or record the answer again."
        fluency_item = {"band": None, "reason": reason, "improve": ""}
        not_assessed.insert(0, {"criterion": "fluency_coherence", "reason": reason})
    else:
        fluency_item = {"band": None, "reason": "Fluency was not scored because this answer was typed or has no complete recording.", "improve": ""}
        not_assessed.insert(0, {"criterion": "fluency_coherence", "reason": "Fluency needs a recording: a typed answer shows no speed, pauses or hesitation."})

    grammar_band, g_reason, g_improve, g_data = _grammar(text, errors, words, spoken=True)
    lex_band, l_reason, l_improve = _lexis(profile, errors, words)
    limit = _band(fullness, [(0.6, CAP), (0.4, 6.0), (0.2, 5.0)], 4.0)
    criteria = {
        "fluency_coherence": fluency_item,
        "lexical_resource": {"band": min(lex_band, limit), "reason": l_reason, "improve": l_improve},
        "grammatical_range": {"band": min(grammar_band, limit), "reason": g_reason, "improve": g_improve},
        "pronunciation": {"band": None, "reason": not_assessed[-1]["reason"], "improve": ""},
    }
    strengths, weaknesses, advice = [], [], []
    if 0.8 <= fullness:
        strengths.append("The answer is developed enough to show your language.")
    else:
        weaknesses.append(f"The answer is short ({words} words). For this task aim for about {target} words.")
    if len(linkers) >= 3:
        strengths.append("You connect ideas in several ways: " + ", ".join(linkers) + ".")
    else:
        missing = [k for k in ("contrast", "cause and result", "example") if k not in linkers]
        weaknesses.append("Few linking devices" + (f"; there is no clear {missing[0]} link." if missing else "."))
    if g_data["error_density"] <= 1 and words >= 25:
        strengths.append("Few errors in the common patterns that the offline checker knows.")
    if part == 1 and words > 90 * len(items):
        weaknesses.append("Part 1 answers should be about two or three sentences; save long development for Parts 2 and 3.")
    if part == 2:
        advice.append("Cover the bullets in order, but spend most of your time on the last one: it allows feelings, reasons and richer grammar.")
    if part == 3:
        advice.append("Structure Part 3 answers as opinion → reason → example → contrast or consequence.")
    return _finish(criteria, errors, text, profile, {
        "strengths": strengths, "weaknesses": weaknesses, "structure_advice": advice, "linking": linkers, "statistics": {**stats, **g_data}, "not_assessed": not_assessed,
        "overall_note": "Provisional average of the criteria that could be measured offline; it is not a full IELTS Speaking band."})


# ---------------------------------------------------------------- writing
def _letter_features(text: str, prompt: str) -> tuple[list[str], list[str], float]:
    good, bad, penalty = [], [], 0.0
    greeting = re.search(r"^\s*(dear\b[^\n,]*|hi\b[^\n,]*|hello\b[^\n,]*)", text, re.I)
    formal = not re.search(r"\bfriend|neighbour|cousin|relative\b", prompt, re.I)
    if greeting:
        good.append(f"The letter opens with a greeting (“{greeting[1].strip()}”).")
        if formal and re.match(r"(hi|hello)\b", greeting[1].strip(), re.I):
            bad.append("“Hi/Hello” is too informal for this reader; use “Dear Sir or Madam” or “Dear Mr/Ms …”.")
            penalty += 0.5
    else:
        bad.append("Start with a greeting that suits the reader, such as “Dear Sir or Madam” or “Dear Anna”.")
        penalty += 0.5
    if re.search(r"(yours (?:faithfully|sincerely)|(?:best|kind|warm) (?:regards|wishes)|all the best|take care|see you soon|lots of love|regards)\W*[\w .]*\s*$", text, re.I):
        good.append("The letter closes appropriately.")
    else:
        bad.append("Finish with a closing phrase, e.g. “Yours faithfully” (formal) or “Best wishes” (friendly).")
        penalty += 0.5
    informal = INFORMAL.findall(text)
    if formal and (informal or len(CONTRACTION.findall(text)) >= 2):
        bad.append("The tone is mixed: avoid contractions and informal words in a formal or semi-formal letter.")
        penalty += 0.5
    if formal and not re.search(r"\bI am writing|I'm writing|just (?:writing|a quick)|thank you for|thanks for|how are you|it was (?:great|lovely)|great to hear", text, re.I):
        bad.append("State the purpose of the letter in the first lines.")
    return good, bad, penalty


def _overlap(prompt: str, text: str) -> float:
    key = {w.lower() for w in words_of(prompt) if w.lower() not in STOP and len(w) > 3} - {"discuss", "views", "give", "opinion", "agree", "disagree", "extent", "reasons",
        "examples", "write", "letter", "summarise", "information", "main", "features", "comparisons", "relevant", "chart", "graph", "below", "shows", "answer", "include", "knowledge", "experience"}
    if not key:
        return 1.0
    bases = {v for w in words_of(text) for v in dictionary.variants(w)}
    return sum(1 for w in key if set(dictionary.variants(w)) & bases) / len(key)


def assess_writing(task: int, category: str, prompt: str, text: str, ielts_type: str = "academic") -> dict:
    words, paras, sents = count_words(text), paragraphs_of(text), sentences_of(text)
    errors, profile = _errors(text, spoken=False), vocabulary_profile(text, prompt)
    linkers, letter = _linkers(text), task == 1 and ielts_type == "general"
    minimum = 250 if task == 2 else 150
    good, bad, weak_arguments, unsupported, structure = [], [], [], [], []
    overlap = _overlap(prompt, text)
    body = paras[1:-1] if len(paras) >= 3 else paras

    # ---- task response / achievement
    band = 7.0
    if task == 2:
        intro, end = paras[0] if paras else "", paras[-1] if paras else ""
        needs_position = category in ("Opinion essay", "Discussion essay", "Advantages and disadvantages", "Direct question")
        if POSITION.search(intro) or (needs_position is False and len(intro.split()) > 20):
            good.append("The introduction makes your position or purpose clear.")
        elif POSITION.search(text):
            band -= 0.5
            bad.append("Your opinion appears late. State it in the introduction so that the whole essay supports it.")
        elif needs_position:
            band -= 1.0
            bad.append("No clear personal position was found, although this task asks for one.")
        if len(paras) >= 3 and (CONCLUSION.search(end) or POSITION.search(end)):
            good.append("The essay ends with a conclusion.")
        else:
            band -= 0.5
            bad.append("Add a short conclusion that answers the question directly.")
        for number, paragraph in enumerate(body, 2 if len(paras) >= 3 else 1):
            evidence = len(SUPPORT.findall(paragraph))
            if len(paragraph.split()) < 45:
                weak_arguments.append({"paragraph": number, "text": sentences_of(paragraph)[0][:160], "comment": "This paragraph is too short to develop an idea. Explain why the point is true and what follows from it."})
            elif evidence < 1:
                weak_arguments.append({"paragraph": number, "text": sentences_of(paragraph)[0][:160], "comment": "The main point is stated but hardly explained. Add a reason and one specific example."})
        if weak_arguments:
            band -= 0.5 if len(weak_arguments) < len(body) else 1.0
        for sentence in sents:
            if ABSOLUTE.search(sentence) and not SUPPORT.search(sentence):
                unsupported.append({"text": sentence[:200], "comment": "This is an absolute claim without support. Soften it (“tends to”, “in many cases”) or give evidence."})
        if len(unsupported) >= 2:
            band -= 0.5
        if not re.search(r"\b(?i:for example|for instance|such as|a case in point|to illustrate|in my (?:own )?(?:country|city)|consider|take the|when i|e\.g)\b|[a-z,] [A-Z][a-z]{2,}", text):
            bad.append("No specific example was found. One concrete example per body paragraph is usually enough.")
    elif letter:
        g, b, penalty = _letter_features(text, prompt)
        good, bad, band = good + g, bad + b, band - penalty
    else:
        if OVERVIEW.search(text):
            good.append("An overview of the main features was found.")
        else:
            band -= 1.5
            bad.append("No overview was found. Without a clear summary of the main trends or stages, this criterion is normally limited to band 5.")
        if category not in ("Process diagram", "Map") and not re.search(r"map|process|diagram", category, re.I):
            figures = len(re.findall(r"\d", text)) and len(re.findall(r"\d[\d.,]*", text))
            if figures >= 5:
                good.append(f"You support the description with data ({figures} figures).")
            else:
                band -= 0.5
                bad.append("Select more key figures from the chart to support your main points.")
            if not re.search(r"\b(whereas|while|compared|than|in contrast|by contrast|similar|respectively|both|double|twice|half)\b", text, re.I):
                band -= 0.5
                bad.append("Make comparisons between categories instead of describing them one by one.")
        if re.search(r"\b(i think|i believe|in my opinion|because people)\b", text, re.I):
            band -= 0.5
            bad.append("Do not give opinions or reasons in Academic Task 1; report only what the visual shows.")
    if overlap < (0.2 if letter else 0.35):
        band = min(band - 1, 5.0)
        bad.insert(0, "The answer shares few key ideas with the question. Check that you answer exactly what was asked.")
    if words < minimum:
        short = words / minimum
        band = min(band, 6.0 if short >= 0.9 else 5.0 if short >= 0.7 else 4.0 if short >= 0.4 else 3.0)
        bad.insert(0, f"The answer has {words} words; the task requires at least {minimum}.")
    elif task == 2 and words > 330:
        bad.append("The essay is long. In your practice, 270–290 words leave time to check accuracy.")
    elif task == 2 and 270 <= words <= 290:
        good.append("The length is in your target range of 270–290 words.")
    if not good:
        good.append("The answer addresses the topic." if overlap >= 0.35 else "You have a first draft to build on.")
    task_band = max(3.0, min(round_down(band), CAP))
    if words < minimum:
        task_reason, task_step = bad[0], ("Reach the minimum length first: " + ("develop each body paragraph with a reason and a specific example." if task == 2 else
                                          "cover every bullet point in two or three sentences." if letter else "describe the main groups in two detail paragraphs with key figures."))
    elif bad:
        task_reason, task_step = f"{words} words. {good[0]}", bad[0]
    else:
        task_reason, task_step = f"{words} words; the main requirements of the task were found.", "Develop each main idea one step further: why does it matter, and to whom?"

    # ---- coherence and cohesion
    cohesion = 7.0
    if task == 2 or not letter:
        wanted = "four or five" if task == 2 else "three or four"
        if len(paras) < 3:
            cohesion -= 1.5
            structure.append(f"Use {wanted} paragraphs. This answer has {len(paras)}.")
        elif len(paras) > (6 if task == 2 else 5):
            cohesion -= 0.5
            structure.append("There are many very short paragraphs. Group connected ideas together.")
        else:
            structure.append(f"{len(paras)} paragraphs: a suitable structure.")
    elif len(paras) < 4:
        cohesion -= 0.5
        structure.append("Give each bullet point its own paragraph in a letter.")
    starts = [s for s in sents if re.match(r"(moreover|furthermore|in addition|additionally|firstly|secondly|thirdly|however|therefore|consequently|besides|also|finally|on the other hand|nowadays)\b", s, re.I)]
    if len(linkers) < 3:
        cohesion -= 0.5
        structure.append("Use a wider range of cohesive devices (contrast, result, example), and refer back with “this”, “such” or “these”.")
    if len(sents) >= 6 and len(starts) / len(sents) > 0.4:
        cohesion -= 0.5
        structure.append("Too many sentences begin with a linking word. This sounds mechanical; link inside sentences as well.")
    lengths = [len(p.split()) for p in body]
    if task == 2 and len(lengths) >= 2 and min(lengths) < max(lengths) * 0.4:
        cohesion -= 0.5
        structure.append("The body paragraphs are unbalanced. Develop the shorter one.")
    if words < minimum * 0.7:
        cohesion = min(cohesion, 5.0)
    cohesion = max(3.5, min(round_down(cohesion), CAP))
    problems = [s for s in structure if "suitable structure" not in s]

    grammar_band, g_reason, g_improve, g_data = _grammar(text, errors, words, spoken=False)
    lex_band, l_reason, l_improve = _lexis(profile, errors, words)
    limit = 7.0 if words >= minimum * 0.8 else 6.0 if words >= minimum * 0.5 else 5.0 if words >= 50 else 4.0
    register = []
    if not letter:
        if (found := CONTRACTION.findall(text)):
            register.append({"text": ", ".join(dict.fromkeys(x.strip() for x in [m[0] for m in CONTRACTION.finditer(text)][:5])), "comment": "Avoid contractions in academic writing."})
        if (found := INFORMAL.findall(text)):
            register.append({"text": ", ".join(dict.fromkeys(x.lower() for x in found)), "comment": "These words are too informal for an essay or report."})
    criteria = {
        "task_achievement": {"band": task_band, "reason": task_reason, "improve": task_step},
        "coherence_cohesion": {"band": cohesion, "reason": " ".join(structure[:2]), "improve": problems[-1] if problems else "Check that every paragraph has one clear central idea."},
        "lexical_resource": {"band": min(lex_band, limit), "reason": l_reason, "improve": l_improve},
        "grammatical_range": {"band": min(grammar_band, limit), "reason": g_reason, "improve": g_improve},
    }
    return _finish(criteria, errors, text, profile, {
        "strengths": good, "weaknesses": bad, "structure_advice": structure, "weak_arguments": weak_arguments, "unsupported_statements": unsupported[:5], "register": register,
        "linking": linkers, "statistics": {"words": words, "paragraphs": len(paras), "sentences": len(sents), "average_sentence": round(words / max(len(sents), 1), 1), **g_data},
        "not_assessed": [], "overall_note": "Offline estimate from measurable features. It cannot judge the quality of ideas or how natural the language sounds."})
