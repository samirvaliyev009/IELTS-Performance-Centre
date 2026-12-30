"""Offline grammar checker: precise patterns for frequent IELTS learner errors, including typical
Azerbaijani-speaker transfer errors. It is deliberately conservative: it misses mistakes rather than
inventing them, and the interface says so. Every rule is regression-tested against the bundled model answers."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from . import dictionary

# category -> grammar topic slug (None = no matching grammar unit)
CATEGORIES: dict[str, str | None] = {
    "Subject-verb agreement": "subject-verb-agreement",
    "Articles": "articles",
    "Prepositions": "prepositions",
    "Present tenses": "present-tenses",
    "Past tenses": "past-tenses",
    "Perfect tenses": "perfect-tenses",
    "Future forms": "future-forms",
    "Passive voice": "passive-voice",
    "Conditionals": "conditionals",
    "Relative clauses": "relative-clauses",
    "Modal verbs": "modal-verbs",
    "Gerunds and infinitives": "gerunds-infinitives",
    "Complex sentences": "complex-sentences",
    "Conjunctions": "conjunctions",
    "Reported speech": "reported-speech",
    "Punctuation": "punctuation",
    "Singular and plural nouns": "articles",
    "Comparatives": None,
    "Word choice": None,
    "Word order": "complex-sentences",
    "Spelling": None,
}

IRREGULAR = {  # base: (past, participle)
    "go": ("went", "gone"), "come": ("came", "come"), "see": ("saw", "seen"), "take": ("took", "taken"), "make": ("made", "made"),
    "give": ("gave", "given"), "eat": ("ate", "eaten"), "write": ("wrote", "written"), "know": ("knew", "known"),
    "speak": ("spoke", "spoken"), "drink": ("drank", "drunk"), "begin": ("began", "begun"), "drive": ("drove", "driven"),
    "fall": ("fell", "fallen"), "forget": ("forgot", "forgotten"), "choose": ("chose", "chosen"), "break": ("broke", "broken"),
    "become": ("became", "become"), "do": ("did", "done"), "grow": ("grew", "grown"), "rise": ("rose", "risen"), "swim": ("swam", "swum"),
    "get": ("got", "got"), "have": ("had", "had"), "find": ("found", "found"), "tell": ("told", "told"), "say": ("said", "said"),
    "buy": ("bought", "bought"), "leave": ("left", "left"), "build": ("built", "built"), "teach": ("taught", "taught"),
    "send": ("sent", "sent"), "sell": ("sold", "sold"), "spend": ("spent", "spent"), "bring": ("brought", "brought"),
    "think": ("thought", "thought"), "feel": ("felt", "felt"), "meet": ("met", "met"), "sleep": ("slept", "slept"), "wake": ("woke", "woken"), "wear": ("wore", "worn"), "win": ("won", "won"), "run": ("ran", "run"), "keep": ("kept", "kept"),
}
PAST_TO_BASE = {past: base for base, (past, _) in IRREGULAR.items()} | {"was": "be", "were": "be"}
REGULAR = """agree ask help work live like want need play study learn watch visit travel use try start stop look love enjoy talk listen
walk cook change improve develop create reduce solve produce prepare practise provide allow cause increase decrease believe prefer
decide explain discuss finish open close move stay join follow save waste earn achieve communicate understand read focus manage
support protect encourage consider choose relax share rain snow happen matter invest continue control respect""".split()
VERBS = set(REGULAR) | set(IRREGULAR) | {"be", "read", "understand", "put", "cut", "pay", "lose", "hear", "let", "set", "sit", "stand"}
DOUBLING = {"get", "run", "swim", "stop", "begin", "forget", "put", "cut", "win", "let", "set", "sit", "travel"}


def gerund(verb: str) -> str:
    if verb == "travel":
        return "travelling"
    if verb in DOUBLING:
        return verb + verb[-1] + "ing"
    if verb.endswith("ie"):
        return verb[:-2] + "ying"
    if verb.endswith("e") and not verb.endswith(("ee", "oe", "ye")) and verb != "be":
        return verb[:-1] + "ing"
    return verb + "ing"


GERUND_TO_BASE = {gerund(v): v for v in VERBS}


def third(verb: str) -> str:
    if verb in ("have", "be", "do", "go"):
        return {"have": "has", "be": "is", "do": "does", "go": "goes"}[verb]
    if verb.endswith("y") and verb[-2] not in "aeiou":
        return verb[:-1] + "ies"
    return verb + ("es" if verb.endswith(("s", "sh", "ch", "x", "o", "z")) else "s")


def participle(verb: str) -> str:
    if verb in IRREGULAR:
        return IRREGULAR[verb][1]
    if verb.endswith("e"):
        return verb + "d"
    if verb.endswith("y") and verb[-2] not in "aeiou":
        return verb[:-1] + "ied"
    return verb + ("ped" if verb == "stop" else "led" if verb == "travel" else "ed")


THIRD_TO_BASE = {third(v): v for v in VERBS if v != "be"}
PLURALS = {"person": "people", "child": "children", "man": "men", "woman": "women", "country": "countries", "city": "cities",
           "activity": "activities", "opportunity": "opportunities", "company": "companies", "family": "families", "hobby": "hobbies",
           "university": "universities", "technology": "technologies", "difficulty": "difficulties"} | {
    n: n + "s" for n in """problem reason way thing advantage disadvantage benefit place factor issue friend student teacher parent cause solution
    example book film subject sport car shop park question idea year month week day hour minute job skill language animal game village
    building school worker employee government area building brother sister cousin dog cat tree river photo message course exam test lesson mistake result effect change point type kind""".split()}
COUNT = "|".join(sorted(PLURALS, key=len, reverse=True))
FOLLOW = r"(?=\s*(?:[.,;:!?)]|$)|\s+(?:and|or|but|in|of|that|which|who|is|are|was|were|have|has|for|to|because|with|on|at|when|where|can|could|should|will|from|such|like|about|we|I|they|if|so|than|as|work|live|like|think|want|need|use|go|do|play|study|make|take)\b)"
PEOPLE = r"(?:people|children|parents|students|teachers|teenagers|governments|companies|countries|tourists|workers|employees|men|women)"
PREPOSITIONS = set("of for with about to on among between from by around in at without against like than as".split())
AUXILIARIES = set("let make makes made help helped helps see saw watch watched hear heard do does did can could will would should must may might shall "
                  "have and or nor whether suggest recommend demand insist to not cannot can't don't doesn't didn't won't".split())

Guard = Callable[[re.Match[str], str], bool]


def _words_before(match: re.Match[str], text: str, count: int = 4) -> list[str]:
    """Words of the same clause that stand before the match, nearest last."""
    clause = re.split(r"[.!?;,:\n]|\bfor (?:example|instance)\b", text[: match.start()], flags=re.IGNORECASE)[-1]
    return re.findall(r"[a-z']+", clause.lower())[-count:]


def subject_position(match: re.Match[str], text: str) -> bool:
    before = _words_before(match, text)
    if set(before) & PREPOSITIONS or any(w.endswith("ing") for w in before):  # "supervising teenagers takes time"
        return False
    return not (before and before[-1] in AUXILIARIES)


def not_after(*words: str) -> Guard:
    banned = set(words)
    return lambda m, text: not (_words_before(m, text, 1) and _words_before(m, text, 1)[-1] in banned)


def no_auxiliary(match: re.Match[str], text: str) -> bool:
    before = _words_before(match, text, 1)
    return not (before and before[-1] in AUXILIARIES)


@dataclass(frozen=True)
class Rule:
    pattern: re.Pattern[str]
    fix: str | Callable[[re.Match[str]], str | None]
    category: str
    why: str
    guard: Guard | None = None
    written_only: bool = False


RULES: list[Rule] = []


def rule(pattern: str, fix, category: str, why: str, guard: Guard | None = None, written_only: bool = False, case: bool = False) -> None:
    assert category in CATEGORIES, category
    RULES.append(Rule(re.compile(pattern, 0 if case else re.IGNORECASE), fix, category, why, guard, written_only))


def lookup(table: dict[str, str], template: str, index: int):
    """Replacement that inserts table[group(index)] for {x}; returns None (= no match) for unknown words."""
    def fix(m: re.Match[str]) -> str | None:
        value = table.get(m.group(index).lower())
        return None if value is None else m.expand(template.replace("{x}", value))
    return fix


BASES = {v: v for v in VERBS}
GER = {v: gerund(v) for v in VERBS}
SVA, ART, PREP, GI, MOD = "Subject-verb agreement", "Articles", "Prepositions", "Gerunds and infinitives", "Modal verbs"
NOUN, WC, CONJ, PERF = "Singular and plural nouns", "Word choice", "Conjunctions", "Perfect tenses"

# ------------------------------------------------------------ agreement
rule(r"\b(he|she|it)\s+(?:don't|do not)\b", r"\1 doesn't", SVA, "Use “doesn't” after he, she and it.", no_auxiliary)
rule(r"(?:(?<=^)|(?<=[.!?,;]\s)|(?<=\bbecause\s)|(?<=\bbut\s)|(?<=\bwhen\s)|(?<=\bif\s)|(?<=\balthough\s)|(?<=\bso\s)|(?<=\band\s))(he|she|it)\s+"
     r"(" + "|".join(sorted((VERBS - {"be", "put", "cut", "let", "set", "read"}) | {"depend", "mean", "seem", "bring", "show"})) + r")\b",
     lambda m: f"{m[1]} {third(m[2].lower())}", SVA, "A present-simple verb needs -s after he, she and it.")
rule(r"\b(I|you|we|they)\s+(has|does|doesn't)\b", lambda m: f"{m[1]} " + {"has": "have", "does": "do", "doesn't": "don't"}[m[2].lower()],
     SVA, "Use the base form (have, do, don't) after I, you, we and they.", subject_position)
rule(r"\b(we|they|you)\s+(is|was)\b", lambda m: f"{m[1]} " + {"is": "are", "was": "were"}[m[2].lower()], SVA,
     "“You”, “we” and “they” take are or were.", subject_position)
rule(rf"\b({PEOPLE}|they|we|you)\s+(thinks|goes|likes|wants|needs|has|lives|works|uses|makes|takes|knows|prefers|spends|believes|tries|buys|gets|becomes|does)\b",
     lookup(THIRD_TO_BASE, r"\1 {x}", 2), SVA, "A plural subject takes a verb without -s.", subject_position)
rule(rf"\b({PEOPLE})\s+(is|was)\b", lambda m: f"{m[1]} " + {"is": "are", "was": "were"}[m[2].lower()], SVA,
     "“People” and other plural nouns take a plural verb.", subject_position)
rule(r"\bthere\s+is\s+(many|several|two|three|four|five|six|various|numerous|some people|a few|few)\b", r"there are \1", SVA,
     "Use “there are” before plural nouns.")
rule(r"\bthere\s+is\s+a lot of\s+(people|things|reasons|ways|problems|children|students|cars|shops|places|parks|advantages|benefits|opportunities)\b",
     r"there are a lot of \1", SVA, "Use “there are” before plural nouns.")
rule(r"\bthere\s+have\s+(?!been\b|to\b|always\b|never\b|recently\b|also\b|already\b)(\w+)", lambda m: f"there {'is' if m[1].lower() in ('a', 'an', 'one', 'no') else 'are'} {m[1]}", SVA,
     "Existence is expressed with “there is/are”, not “there have”.")
rule(r"\b(everyone|everybody|someone|somebody|anyone|nobody|each person|every person)\s+(are|have|were|don't|want|need|think|like)\b",
     lambda m: f"{m[1]} " + {"are": "is", "have": "has", "were": "was", "don't": "doesn't", "want": "wants", "need": "needs", "think": "thinks", "like": "likes"}[m[2].lower()],
     SVA, "Indefinite pronouns such as “everyone” are grammatically singular.", lambda m, t: no_auxiliary(m, t) and not (m[2].lower() == "like") and not_after("if", "than", "as")(m, t))
rule(r"\b(my|his|her|our)\s+(mother|father|brother|sister|friend|teacher|wife|husband|son|daughter|boss|city|country)\s+"
     r"(have|like|want|live|work|help|play|think|love|cook|teach|say|give|make|take|need|know|go)\b",
     lambda m: f"{m[1]} {m[2]} {third(m[3].lower())}", SVA, "A singular subject needs a verb with -s in the present simple.", subject_position)
rule(r"\bthe number of\s+((?:(?!who|that|which|and)\w+\s+){1,3})(have|are|were)\s+(increased|decreased|risen|fallen|grown|declined|growing|increasing|rising|falling)\b",
     lambda m: f"the number of {m[1]}" + {"have": "has", "are": "is", "were": "was"}[m[2].lower()] + f" {m[3]}", SVA,
     "“The number of…” is singular, so the verb is singular.")
rule(r"\b(it|this)\s+(?:is\s+)?depend\b|\b(that) is depend\b", lambda m: f"{m[1] or m[2]} depends", SVA, "Say “it depends (on)”.", no_auxiliary)

# ------------------------------------------------------ singular / plural
_SUPER = r"(?:most\s+\w+|best|biggest|main|major|key|largest|greatest|favourite|worst|important|closest|busiest)\s+"
rule(rf"\bone of (the|my|our|their|his|her|these|those)\s+({_SUPER})?({COUNT}){FOLLOW}",
     lambda m: f"one of {m[1]} {m[2] or ''}{PLURALS[m[3].lower()]}", NOUN, "“One of the…” is followed by a plural noun.")
rule(rf"\b(many|several|various|numerous|few|these|those|two|three|four|five|six|seven|eight|nine|ten|a lot of|lots of|different)\s+({COUNT}){FOLLOW}",
     lookup(PLURALS, r"\1 {x}", 2), NOUN, "Use a plural noun after words that mean more than one.",
     lambda m, t: not (m[1].lower() in ("different", "few") and not_after("a", "the", "an", "that", "this", "each", "every", "very", "one", "no", "any")(m, t) is False))
rule(r"\bthis\s+(things|problems|people|children|countries|reasons|advantages|issues|activities|skills|places|days)\b", r"these \1", NOUN,
     "Use “these” with plural nouns.")
rule(r"\bevery\s+(days|weeks|months|years|students|children|countries|persons|people)\b",
     lambda m: {"children": "every child", "countries": "every country", "persons": "every person", "people": "everyone"}.get(m[1].lower(), "every " + m[1].lower()[:-1]),
     NOUN, "“Every” is followed by a singular noun.")
_UNCOUNT = {"informations": "information", "advices": "advice", "knowledges": "knowledge", "furnitures": "furniture", "equipments": "equipment",
            "homeworks": "homework", "luggages": "luggage", "softwares": "software", "sceneries": "scenery", "traffics": "traffic",
            "pollutions": "pollution", "researchs": "research", "childrens": "children", "womans": "women", "mans": "men", "childs": "children", "foots": "feet"}
rule(r"\bmany\s+(informations|advices|knowledges|furnitures|equipments|homeworks|luggages)\b", lookup(_UNCOUNT, "much {x}", 1), NOUN,
     "This noun is uncountable: use “much” or “a lot of” and no plural -s.")
rule(r"\b(" + "|".join(_UNCOUNT) + r")\b(?!['’])", lookup(_UNCOUNT, "{x}", 1), NOUN,
     "This noun is uncountable or has an irregular plural, so it does not take -s.")
rule(r"\ban?\s+(information|advice|homework|equipment|furniture|people|children|news|luggage)" + FOLLOW, r"\1", NOUN,
     "Do not use a/an with an uncountable or plural noun; say “some” or “a piece of”.")
rule(r"\bmany\s+(information|knowledge|money|advice|homework|equipment|pollution|furniture|traffic|research|work|time)" + FOLLOW, r"much \1", NOUN,
     "Use “much” or “a lot of” with uncountable nouns.")
rule(r"\bmuch\s+(people|problems|things|cars|books|students|countries|friends|reasons|places|children|opportunities)\b", r"many \1", NOUN,
     "Use “many” with countable plural nouns.")
rule(r"\bless\s+(people|cars|students|children|jobs|opportunities|problems|things|hours|tourists|workers)\b", r"fewer \1", NOUN,
     "Use “fewer” with countable nouns and “less” with uncountable nouns.")
rule(r"\banother\s+(people|countries|things|students|children|places|reasons|problems|ways|cities)\b", r"other \1", NOUN,
     "“Another” takes a singular noun; use “other” with plurals.")
rule(r"\bothers\s+(people|countries|things|students|children|places|cities|languages)\b", r"other \1", NOUN, "The adjective “other” never takes -s.")
rule(r"\beach others\b", "each other", NOUN, "The fixed expression is “each other”.")

# ------------------------------------------------------------- articles
_JOB = r"(teacher|student|doctor|engineer|lawyer|manager|programmer|nurse|accountant|designer|journalist|dentist|driver|developer|economist|scientist)"
rule(rf"\b(I am|I'm|he is|she is|he's|she's|he was|she was|I was|to be|become|became|works? as|worked as|working as)\s+{_JOB}{FOLLOW}",
     lambda m: f"{m[1]} {'an' if m[2][0].lower() in 'aeiou' else 'a'} {m[2]}", ART, "A singular job title needs a/an.")
rule(r"\b(in|at|on|with|have|has|had|do|of|for|from)\s+same\s+(\w+)", r"\1 the same \2", ART, "“Same” is preceded by “the”.")
rule(rf"\b(?:the\s+)?most of\s+({PEOPLE})\b", r"most \1", ART, "Say “most people”, or “most of the people” for a specific group.",
     not_after("make", "making", "made", "makes"))
rule(rf"\balmost\s+({PEOPLE})\b", r"almost all \1", ART, "“Almost” needs a quantity word such as “all” or “every”.")
rule(r"\b(in|around|across|all over)\s+world(?=[.,;!?]|$|\s+(?:and|is|are|because|there|people|have|has|today|now)\b)", r"\1 the world", ART, "Say “the world”.")
rule(r"\b(in|to|from)\s+(United States|United Kingdom|UK|USA|Netherlands|Philippines)\b", r"\1 the \2", ART,
     "Plural and “United …” country names take “the”.", case=True)
rule(r"\bthe both\b", "both", ART, "“Both” is not preceded by “the” here.")
rule(r"\ban another\b", "another", ART, "“Another” already contains “an”.")

# ---------------------------------------------------------- prepositions
def prep(pattern: str, fix, why: str, guard: Guard | None = None) -> None:
    rule(pattern, fix, PREP, why, guard)


prep(r"\b(discuss(?:es|ed|ing)?)\s+about\b", r"\1", "“Discuss” takes a direct object without “about”.")
prep(r"\b(emphasi[sz]e[sd]?|emphasi[sz]ing)\s+on\b", r"\1", "“Emphasise” takes a direct object. Compare “put emphasis on”.")
prep(r"\bmention(ed|s)?\s+about\b", r"mention\1", "“Mention” takes a direct object without “about”.")
prep(r"\b(depend(?:s|ed|ing)?)\s+(?:from|of|in)\b", r"\1 on", "The verb is “depend on”.")
prep(r"\b(consist(?:s|ed)?)\s+(?:from|in)\b", r"\1 of", "The expression is “consist of”.")
prep(r"\b(compris(?:es|ed|e))\s+of\b", r"\1", "“Comprise” is used without “of”.", not_after("is", "are", "was", "were", "be"))
prep(r"\b(arriv(?:e|es|ed|ing))\s+to\b", r"\1 at", "Use “arrive at” a place or “arrive in” a city or country.")
prep(r"\b(listen(?:s|ed|ing)?)\s+(music|songs?|podcasts?|the|radio|my|him|her|them|me|classical|pop)\b", r"\1 to \2", "The verb is “listen to”.")
prep(r"\b(wait(?:s|ed|ing)?)\s+(the|my|him|her|them|me|you|us)\b", r"\1 for \2", "The verb is “wait for”.")
prep(r"\bgood\s+in\s+(maths|mathematics|english|languages|sports?|cooking|football|speaking|writing|science|drawing)\b", r"good at \1", "Say “good at” an activity or subject.")
prep(r"\bafraid\s+(?:from|for)\b", "afraid of", "The expression is “afraid of”.")
prep(r"\bproud\s+(?:for|with|from)\b", "proud of", "The expression is “proud of”.")
prep(r"\bsimilar\s+(?:with|as|like)\b", "similar to", "The expression is “similar to”.")
prep(r"\bresponsible\s+(?:of|to)\s+(?=\w+ing\b|the\b|this\b|their\b)", "responsible for ", "Say “responsible for” a task or problem.")
prep(r"\b(participat(?:e|es|ed|ing))\s+(?:to|on|at)\b", r"\1 in", "The verb is “participate in”.")
prep(r"\binterested\s+(?:about|on|with|for|at)\b", "interested in", "The expression is “interested in”.")
prep(r"\b(affect(?:s|ed)?)\s+(?:on|to)\b", r"\1", "“Affect” is a verb with a direct object; the noun is “effect on”.")
prep(r"\b(effects?|impacts?|influence)\s+(?:to|for)\s+(the|our|people|children|health|society|my|their)\b", r"\1 on \2", "Something has an effect, impact or influence “on” something.")
prep(r"\breasons?\s+of\s+(this|these|the)\b", lambda m: m[0].split()[0] + f" for {m[1]}", "The noun is followed by “for”: the reason for something.", not_after("for"))
prep(r"\bsolutions?\s+(?:of|for)\s+(this|the|these)\s+(problems?|issues?)\b", lambda m: m[0].split()[0] + f" to {m[1]} {m[2]}", "We say “a solution to a problem”.")
prep(r"\b(?:in the|on|in) other hand\b", "on the other hand", "The fixed expression is “on the other hand”.")
prep(r"\bin (?:my|his|her|their|our) point of view\b", lambda m: "from" + m[0][2:], "The expression is “from my point of view”.")
prep(r"\bat the (morning|afternoon|evening)\b", r"in the \1", "Use “in” with parts of the day.")
prep(r"\bin (mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?)\b(?!')", r"on \1", "Use “on” with days.")
prep(r"\bon (january|february|april|june|july|august|september|october|november|december)\b(?!\s+(?:\d|the))", r"in \1", "Use “in” with months.")
prep(r"\bon ((?:19|20)\d\d)\b", r"in \1", "Use “in” with years.")
prep(r"\bin (last|next) (year|week|month|summer|winter)\b(?!['’])", r"\1 \2", "No preposition is used before last or next + time.")
prep(r"\bat weekend\b", "at the weekend", "Say “at the weekend” or “at weekends”.")
prep(r"\bin nowadays\b", "nowadays", "“Nowadays” is an adverb and takes no preposition.")
prep(r"\b(go|goes|going|went|come|came)\s+to\s+(home|abroad|there|here)\b", r"\1 \2", "“Home”, “abroad”, “here” and “there” follow the verb without “to”.")
prep(r"\bin abroad\b", "abroad", "“Abroad” is an adverb and takes no preposition.")
prep(r"\b(go|goes|going|went)\s+to\s+(shopping|swimming|fishing|camping|hiking|skiing|jogging|dancing)\b", r"\1 \2", "Say “go shopping”, “go swimming” and so on, without “to”.")
prep(r"\bin (?:the )?internet\b", "on the internet", "The expression is “on the internet”.")
prep(r"\bby (my|his|her|their|our) own\b(?=\s*(?:[.,;!?]|$)|\s+(?:and|because|without|when|if|at)\b)", r"on \1 own", "Say “on my own” or “by myself”.")
prep(r"\bmarried with (him|her|me|someone|my|his|an?)\b(?!\s+(?:child|children|kids|baby|son|daughter|family))", r"married to \1", "The expression is “married to”.")
prep(r"\benter(ed|s|ing)?\s+(?:to|into)\s+(the university|university|college|the room|the school)\b", r"enter\1 \2", "“Enter” a place takes no preposition.")
prep(r"\b(they|people|we|who|students|countries|it|children)\s+(lacks?)\s+of\b", r"\1 \2", "The verb “lack” takes a direct object; only the noun is “lack of”.")
prep(r"\bcongratulat(e|ed|ing)\s+(\w+)\s+for\b", r"congratulat\1 \2 on", "The verb pattern is “congratulate someone on something”.")
prep(r"\bdespite of\b", "despite", "Use “despite” or “in spite of”, never “despite of”.")
prep(r"\bin spite (?!of\b)(the|his|her|their|my|this)\b", r"in spite of \1", "The expression is “in spite of”.")

# ------------------------------------------------------------ verb forms
_SUBJ = r"(I|you|we|they|he|she|it|people|children|students|parents|governments?|teachers)"
rule(rf"\b{_SUBJ}\s+(must|should|may|might|would|will|can|could)\s+to\s+(\w+)", lookup(BASES, r"\1 \2 {x}", 3), MOD,
     "Modal verbs are followed by the base form without “to”.",
     lambda m, t: not ({"everything", "all", "what", "whatever", "as", "anything", "best"} & set(_words_before(m, t, 8))))
rule(r"\b(can|could|must|should|may|might|will|would|can't|cannot|won't|shouldn't|couldn't|wouldn't)\s+(\w+ing)\b", lookup(GERUND_TO_BASE, r"\1 {x}", 2), MOD,
     "Modal verbs are followed by the base form.", not_after("the", "political", "free", "own"))
rule(r"\b(can|could|must|should|may|might|will|would|can't|cannot|won't|shouldn't|couldn't|wouldn't)\s+(\w+s)\b",
     lookup(THIRD_TO_BASE | {"leads": "lead"}, r"\1 {x}", 2), MOD, "Modal verbs are followed by the base form without -s.", not_after("the", "political", "free", "own"))
rule(r"\b(can|could|must|should|may|might|will|would|can't|cannot|won't|shouldn't|couldn't|wouldn't)\s+(went|came|saw|took|made|gave|had|knew|did|became|got|bought)\b",
     lookup(PAST_TO_BASE, r"\1 {x}", 2), MOD, "Modal verbs are followed by the base form, not a past form.", not_after("the", "political", "free", "own"))
rule(r"\b(would|could|should|must|might)\s+of\b", r"\1 have", MOD, "“Would of” is a mishearing of “would have”.")
_PAST = "|".join(k for k in PAST_TO_BASE if k not in ("was", "were"))
rule(rf"\b(didn't|did not|don't|doesn't|does not)\s+({_PAST}|wanted|liked|worked|studied|played|needed|lived)\b",
     lookup(PAST_TO_BASE | {"wanted": "want", "liked": "like", "worked": "work", "studied": "study", "played": "play", "needed": "need", "lived": "live"}, r"\1 {x}", 2),
     "Past tenses", "After do, does or did the main verb stays in the base form.")
rule(r"\b(I|you|we|they|people|he|she|it)\s+not\s+(go|do|like|want|have|know|think|need|work|live|understand|agree|use|make|take|help|play|study|see|eat|get)\b",
     lambda m: f"{m[1]} {'does' if m[1].lower() in ('he', 'she', 'it') else 'do'} not {m[2]}", "Present tenses", "Negative verbs need do or does: “they do not know”.", no_auxiliary)
rule(r"\b(doesn't|does not|didn't|did not|don't)\s+(has|goes|likes|wants|needs|works|makes|takes|knows|thinks|helps)\b", lookup(THIRD_TO_BASE, r"\1 {x}", 2), SVA,
     "After do, does or did the main verb stays in the base form.")
rule(rf"\b(did)\s+(I|you|he|she|we|they)\s+({_PAST})\b", lookup(PAST_TO_BASE, r"\1 \2 {x}", 3), "Past tenses", "After “did” the main verb stays in the base form.")
rule(r"\bto\s+(went|came|saw|took|gave|ate|wrote|knew|spoke|bought|became|began|chose|drove)\b", lookup(PAST_TO_BASE, "to {x}", 1), GI,
     "The infinitive is “to” + base form.")
rule(r"\b(enjoy(?:s|ed)?|avoid(?:s|ed)?|finish(?:es|ed)?|practi[sc]e[sd]?|dislikes?|disliked|suggest(?:s|ed)?|considers?|considered|recommend(?:s|ed)?|quit)\s+to\s+(\w+)",
     lookup(GER, r"\1 {x}", 2), GI, "This verb is followed by the -ing form.", not_after("is", "are", "was", "were", "been", "be", "their", "the", "a", "common", "good", "my", "our", "his", "her"))
rule(r"\b(look(?:s|ing|ed)?\s+forward\s+to)\s+(\w+)", lookup(GER, r"\1 {x}", 2), GI, "“To” is a preposition here, so the -ing form follows.")
rule(r"\b(interested in|good at|bad at|instead of|keen on|capable of|afraid of|tired of|fond of|succeed in|insist on|think about|before|after|by|without|despite)\s+(go|learn|study|make|play|watch|read|travel|speak|meet|write|cook|improve|eat|buy|become|have|see|use|take|get|do|spend)\b(?!\s*[-,.])",
     lookup(GER, r"\1 {x}", 2), GI, "A verb after a preposition takes the -ing form.",
     lambda m, t: m[1].lower() not in ("before", "after", "by", "without") or m[2].lower() not in ("study", "use", "play", "work", "travel", "see", "have", "do", "read", "cook", "buy"))
rule(r"\binterested to (go|study|play|watch|read|make|travel|work|become|do|speak|use)\b", lookup(GER, "interested in {x}", 1), GI, "“Interested” is followed by “in” + -ing.")
rule(r"\b(decid(?:e|ed|es)|refus(?:e|ed|es)|promis(?:e|ed|es))\s+(\w+ing)\b", lookup(GERUND_TO_BASE, r"\1 to {x}", 2), GI, "This verb is followed by “to” + base form.")
rule(r"\b(want|wants|wanted|need|needs|needed|hope|hopes|plan|plans|decided|would like|'d like)\s+(go|learn|study|buy|become|visit|improve|make|get|see|speak|travel|live)\b",
     lookup(BASES, r"\1 to {x}", 2), GI, "This verb is followed by “to” + base form.", not_after("the", "a", "their", "our", "my", "his", "her", "study", "career", "business", "of", "no"))
rule(r"\b(want|wants|wanted|like|need|needs|needed)\s+to\s+(\w+ing)\b", lookup(GERUND_TO_BASE, r"\1 to {x}", 2), GI, "The infinitive is “to” + base form.")
rule(r"\b(makes?|made|let|lets)\s+(me|us|him|them|you|people|children|students)\s+to\s+(\w+)", lookup(BASES, r"\1 \2 {x}", 3), GI,
     "After make or let + object, use the base form without “to”.", not_after("been"))
rule(r"\bfor\s+(learn|improve|get|make|become|find|understand|develop|reduce|solve|buy|achieve|earn|communicate|create|have|go|see|prepare|protect)\b(?!\s*-)",
     r"to \1", GI, "Purpose is expressed with “to” + base form, not “for” + verb.", not_after("as", "except"))
rule(r"\b(spen(?:d|ds|t|ding)\s+(?:\w+\s+){0,3}(?:time|money|hours?|years?))\s+(?:for|to)\s+(\w+)",
     lambda m: (lambda v: f"{m[1]} {v}" if v else None)(GER.get(m[2].lower()) or (m[2] if m[2].lower() in GERUND_TO_BASE else None)), GI,
     "Say “spend time doing something”.")
rule(r"\b(I|we|he|she|they|people)\s+used\s+to\s+(\w+ing)\b", lookup(GERUND_TO_BASE, r"\1 used to {x}", 2), "Past tenses", "A past habit is “used to” + base form.")
rule(r"\b(I|we|he|she|they|people)\s+use\s+to\s+(\w+)", lookup(BASES, r"\1 used to {x}", 2), "Past tenses", "A past habit is “used to” + base form.", no_auxiliary)

# ---------------------------------------------------------------- tenses
rule(r"\b(I am|I'm|we are|they are|he is|she is|people are|we're|they're)\s+(agree|disagree|want|think|believe|prefer|need|know|have|live|go|study|depend)\b",
     lambda m: re.split(r"\s+(?:am|are|is)$|'m$|'re$", m[1], flags=re.I)[0] + " " + (third(m[2].lower()) if m[1].lower() in ("he is", "she is") else m[2]),
     "Present tenses", "Do not put am, is or are before a base verb: say “I agree”, “they live”.")
rule(r"\b(am|is|are|was|were)\s+(knowing|wanting|believing|preferring|belonging|owning|containing|consisting|liking|hating)\b",
     lambda m: ({"know": "knew", "belong": "belonged"}.get(GERUND_TO_BASE.get(m[2].lower(), m[2][:-3]), participle(GERUND_TO_BASE.get(m[2].lower(), m[2][:-3])))
                if m[1].lower() in ("was", "were") else (third if m[1].lower() == "is" else str)(GERUND_TO_BASE.get(m[2].lower(), m[2][:-3]))),
     "Present tenses", "State verbs are not normally used in continuous tenses.")
rule(r"\b(have|has|had|haven't|hasn't|having)\s+(went|came|saw|took|gave|ate|wrote|knew|spoke|drank|began|drove|fell|forgot|chose|broke|became|did|grew|rose|swam)\b",
     lookup({v[0]: v[1] for v in IRREGULAR.values()}, r"\1 {x}", 2), PERF, "Perfect tenses need the past participle (third form).")
rule(r"\bI\s+(live|work|study|know)\b((?:(?!who|that|because|but|and)[\w\s'])*?)\s+(for\s+(?:\w+\s+)?(?:\w+)\s+years|since\s+\w+)",
     lambda m: f"I have {participle(m[1].lower())}{m[2]} {m[3]}", PERF, "For a situation that began in the past and continues, use the present perfect.")
rule(r"\bI(?:'m| am)\s+(\w+ing)\b((?:(?!who|that|because|but|and)[\w\s'])*?)\s+(for\s+(?:\w+\s+)?(?:\w+)\s+years|since\s+(?:\d{4}|childhood|I was|last))",
     r"I have been \1\2 \3", PERF, "For an activity that began in the past and continues, use the present perfect continuous.")
rule(r"\b(have|has)\s+(\w+ed|gone|been|seen|taken|made|bought|met|had|written|read|found)\b((?:(?!since|who|which|that|where|when|I|he|she|they|we|than|the|over|in|during|for|from|until|by|about|of)\b\w+\s*|\s+){0,6})\s*\b(yesterday|last (?:week|month|year|night|summer|winter)|(?:\w+) (?:years|months|weeks|days) ago)\b",
     lambda m: (lambda v: f"{v}{m[3] if m[3].strip() else ' '}{m[4]}")(m[2] if m[2].endswith("ed") else {IRREGULAR[b][1]: IRREGULAR[b][0] for b in IRREGULAR}.get(m[2].lower(), {"been": "was/were"}.get(m[2].lower(), m[2]))),
     PERF, "With a finished time such as “yesterday” or “two years ago”, use the past simple.")
rule(r"\b(I|he|she|we|they)\s+born\b", lambda m: f"{m[1]} {'were' if m[1].lower() in ('we', 'they') else 'was'} born", "Passive voice", "Say “was/were born”.")
rule(r"\b(?:I am|I'm|he is|she is)\s+graduated\b", lambda m: ("I" if m[0][0] in "Ii" else m[0].split()[0]) + " graduated", "Past tenses", "“Graduate” is active: “I graduated from…”.")
rule(r"\b(I|he|she)\s+(?:have|has)\s+(\w+|\d+)\s+years?(\s+old)\b", lambda m: f"{m[1]} {'am' if m[1].lower() == 'i' else 'is'} {m[2]} years old", WC, "Age is expressed with “be”, not “have”.")

# --------------------------------------------------------------- passive
rule(r"\b(is|are|was|were|been)\s+(build|make|give|take|teach|send|write|speak|sell|spend|break|choose|produce|consider)\b(?!\s*-)",
     lambda m: f"{m[1]} {participle(m[2].lower())}", "Passive voice", "The passive is formed with be + past participle.",
     lambda m, t: not_after("do", "does", "did", "is", "step", "goal", "aim", "thing", "job")(m, t))
rule(r"\b(?:is|are|was|were)\s+(happened|occurred|existed|died|disappeared|belonged)\b", r"\1", "Passive voice", "This verb has no object, so it cannot be passive.")
rule(r"\b(is|are)\s+(consisted of|depended on)\b", lambda m: ({"consisted of": ("consists of", "consist of"), "depended on": ("depends on", "depend on")}[m[2].lower()][m[1].lower() == "are"]),
     "Passive voice", "This verb is not used in the passive.")

# ----------------------------------------------- conditionals and wishes
rule(r"\bif\s+(I|you|he|she|it|we|they|people|governments|the government)\s+will\s+(\w+)",
     lambda m: f"if {m[1]} " + (third(m[2].lower()) if m[1].lower() in ("he", "she", "it", "the government") else "are" if m[2].lower() == "be" else m[2]) if m[2].lower() in VERBS else None,
     "Conditionals", "In a real future condition the if-clause takes the present simple.",
     not_after("ask", "asked", "asks", "wonder", "wondered", "know", "see", "doubt", "sure", "unsure", "matter", "tell"))
rule(r"\bif\s+(I|you|he|she|it|we|they|people|governments|the government)\s+would\s+(?!like\b|rather\b|prefer\b)(\w+)",
     lambda m: f"if {m[1]} " + ("were" if m[2].lower() == "be" else IRREGULAR[m[2].lower()][0] if m[2].lower() in IRREGULAR else participle(m[2].lower())) if m[2].lower() in VERBS else None,
     "Conditionals", "Use the past simple, not “would”, in the if-clause of an unreal condition.",
     not_after("ask", "asked", "asks", "wonder", "wondered", "know", "knew", "see", "doubt", "sure", "unsure", "matter", "tell"))
rule(r"\bwish\s+(I|we|he|she|they|it)\s+(can|am|is|are|will|have|has)\b",
     lambda m: f"wish {m[1]} " + {"can": "could", "am": "were", "is": "were", "are": "were", "will": "would", "have": "had", "has": "had"}[m[2].lower()], "Conditionals",
     "“Wish” is followed by a past form for an unreal present.")

# ------------------------------------------------------------- reporting
rule(r"\b(explain(?:s|ed)?)\s+(me|us|him|you)\b", r"\1 to \2", "Reported speech", "The pattern is “explain something to someone”.")
rule(r"\b(said|says)\s+(me|us|him|them)\b", lambda m: ("told " if m[1].lower() == "said" else "tells ") + m[2], "Reported speech", "Use “tell” with a person as object, “say” without one.")
rule(r"\b(he|she|they|teacher|we)\s+told\s+that\b", r"\1 said that", "Reported speech", "“Tell” needs a person: “told me that”; otherwise use “said that”.")
rule(r"\bsuggest(ed|s)?\s+(me|us|him|them)\s+to\b", lambda m: f"suggest{m[1] or ''} that " + {"me": "I", "us": "we", "him": "he", "them": "they"}[m[2].lower()],
     "Reported speech", "“Suggest” is followed by a that-clause or an -ing form.")

# ------------------------------------------------- clauses and connectors
rule(r"\b(although|though|even though)\b([^.?!;,]{3,110}),\s*but\b", r"\1\2,", CONJ, "Use either “although” or “but”, not both.")
rule(r"(?:(?<=^)|(?<=[.!?]\s))because\b([^.?!;,]{3,110}),\s*so\b(?!\s+that)", r"Because\1,", CONJ, "Use either “because” or “so”, not both.")
rule(r"\bbecause of\s+(I|he|she|they|we|it|there)\s+(is|are|was|were|have|has|can|do|did|want|need|am)\b", r"because \1 \2", CONJ,
     "“Because of” is followed by a noun; use “because” before a clause.")
rule(r"\b(?:despite|in spite of)\s+(I|he|she|they|we|there|it)\s+(is|are|was|were|have|has|had|can|do|did|am|\w+ed)\b", r"although \1 \2", CONJ,
     "“Despite” is followed by a noun or -ing form; use “although” before a clause.")
rule(r"\b(people|person|man|woman|men|women|children|child|students?|teachers?|parents|friends?|workers?|someone|everyone)\s+which\b", r"\1 who", "Relative clauses",
     "Use “who” or “that” for people.")
rule(r"\b(?:the )?reason (?:why )?(?:[^.?!;,]{0,60})\bis because\b", lambda m: re.sub(r"is because$", "is that", m[0], flags=re.I), "Complex sentences",
     "“The reason is that…” avoids saying the cause twice.")
rule(r"\bin\s+(my|our)\s+(city|country|town|village|school|area|university)\s*,?\s+(?:have|has)\b", r"in \1 \2 there are", "Complex sentences",
     "The clause has no subject: say “there is/are” or “my city has”.")
rule(r"\b(I|we)\s+with\s+my\s+(friends?|family|brother|sister|parents|wife|husband)\s+(\w+)", r"my \2 and I \3", "Word order", "English coordinates the subjects: “my friend and I”.")
rule(r"\b(I|we|they|he|she|people)\s+very\s+(like|likes|love|loves|enjoy|enjoys|want|wants|hate)\b", r"\1 really \2", "Word order", "“Very” does not modify verbs; use “really” or “very much” at the end.")
rule(r"\b(like|love|enjoy)\s+very much\s+(\w+)(?=[.,!?]|$)", r"\1 \2 very much", "Word order", "“Very much” goes after the object.")

# ----------------------------------------------------------- comparatives
rule(r"\b(?:more|most)\s+(better|worse|easier|cheaper|bigger|smaller|faster|higher|lower|older|younger|healthier|happier|safer|stronger|harder|best|easiest|biggest|cheapest|worst|fastest|healthiest)\b(?!\s*(?:-|education))",
     r"\1", "Comparatives", "The adjective is already comparative or superlative.")
rule(r"\bmore\s+(easy|cheap|big|fast|happy|safe|strong|healthy)\s+(than|for|to)\b",
     lookup({"easy": "easier", "cheap": "cheaper", "big": "bigger", "fast": "faster", "happy": "happier", "safe": "safer", "strong": "stronger", "healthy": "healthier"}, r"{x} \2", 1),
     "Comparatives", "Short adjectives form the comparative with -er.")
rule(r"\b(more|less|better|worse|bigger|cheaper|higher|lower|faster|older|younger|easier|rather|smaller|larger|greater|longer)\s+then\b(?=\s+(?!too\b|and\b|but\b|because\b)\w)", r"\1 than", "Comparatives",
     "Comparisons use “than”; “then” refers to time.")

# ------------------------------------------------------------ word choice
def choice(pattern: str, fix, why: str, guard: Guard | None = None) -> None:
    rule(pattern, fix, WC, why, guard)


choice(r"\b(?:according to|in) my opinion,?\s+I think\b", "in my opinion,", "“In my opinion” and “I think” say the same thing twice.")
choice(r"\baccording to (?:me|my opinion)\b", "in my opinion", "“According to” refers to other sources, not to yourself.")
choice(r"\b(mak(?:e|es|ing)|made)\s+(a photo|photos|a picture|pictures)\b", lambda m: {"make": "take", "makes": "takes", "making": "taking", "made": "took"}[m[1].lower()] + f" {m[2]}", "The collocation is “take a photo”.",
       lambda m, t: "picture" not in m[2].lower())
choice(r"\b(mak(?:e|es|ing)|made)\s+(sports?|homework|my homework|exercises?)\b", lambda m: {"make": "do", "makes": "does", "making": "doing", "made": "did"}[m[1].lower()] + f" {m[2]}", "The collocation is “do sport / homework / exercise”.")
choice(r"\b(do|does|doing|did)\s+(a mistake|mistakes|a decision|decisions|an effort)\b", lambda m: {"do": "make", "does": "makes", "doing": "making", "did": "made"}[m[1].lower()] + f" {m[2]}", "The collocation is “make a mistake / a decision / an effort”.")
choice(r"\b(mak(?:e|es|ing)|made)\s+(?:a )?research\b", lambda m: {"make": "do", "makes": "does", "making": "doing", "made": "did"}[m[1].lower()] + " research", "The collocation is “do / carry out research”.")
choice(r"\b(say|says|said|saying)\s+(lies|a lie|the truth)\b", lambda m: {"say": "tell", "says": "tells", "said": "told", "saying": "telling"}[m[1].lower()] + f" {m[2]}", "The collocation is “tell the truth / a lie”.")
choice(r"\b(?:strong|big|hard)\s+rain\b", "heavy rain", "The collocation is “heavy rain”.")
choice(r"\b(pass|passes|passed)\s+(my|our|their|his|her)?\s*(free )?time\b", lambda m: {"pass": "spend", "passes": "spends", "passed": "spent"}[m[1].lower()] + " " + " ".join(x for x in (m[2], (m[3] or "").strip(), "time") if x), "The collocation is “spend time”.",
       lambda m, t: bool(m[2]))
choice(r"\b(work|works|worked|study|studies|studied|working|studying)\s+(?:very )?hardly\b", r"\1 hard", "“Hardly” means “almost not”; the adverb of “hard” is “hard”.")
choice(r"\b(learn|study|get|take)\s+(?:new |more |some )?knowledge\b", "gain knowledge", "The collocation is “gain / acquire knowledge”.")
choice(r"\bhow (is|are) (it|this|they) called\b", r"what \1 \2 called", "Ask “What is it called?”.")
choice(r"\bhow do you call\b", "what do you call", "Ask “What do you call…?”.")
choice(r"\b(open|close)(s|ed)?\s+the\s+(light|lights|tv|television|computer)\b", lambda m: ("turn" + (m[2] or "") + (" on" if m[1].lower() == "open" else " off")) + f" the {m[3]}", "Electrical devices are turned on or off.")
choice(r"\b(to|will|can|not|don't|may|might|could|would|people|they|we|I)\s+loose\s+(weight|time|money|their|my|our|your|the|a|job|jobs|interest)\b", r"\1 lose \2", "“Lose” is the verb; “loose” is an adjective.")
choice(r"\btheir\s+(is|are|was|were)\b", r"there \1", "“There” introduces existence; “their” shows possession.")
choice(r"\bthere\s+(own|parents|children|lives|jobs?|homes?|families|country|health|opinions?)\b(?!\s+(?:are|is|were|was))", r"their \1", "“Their” shows possession.",
       not_after("live", "work", "out", "over", "up"))
choice(r"\bits\s+(a|an|very|not|important|difficult|because|really|also|better|possible|true|been)\b(?!\s+own)", r"it's \1", "“It's” = it is; “its” shows possession.",
       lambda m, t: m[1].lower() not in ("very", "important") or not_after("of", "to", "with", "and", "for", "in")(m, t))
choice(r"\bit's\s+(own|purpose|impact|effects?|role|population|size|influence|residents|citizens)\b", r"its \1", "“Its” (no apostrophe) shows possession.")
choice(r"\balot\b", "a lot", "“A lot” is two words.")
choice(r"\bto much\b(?!\s+(?:of|more|larger|greater|smaller|lower|higher))", "too much", "“Too” means “more than is good”.")
choice(r"\bnow\s*-?\s*a\s*-?\s*days\b|\bnow days\b|\bnowdays\b", "nowadays", "The word is “nowadays”.")
choice(r"\bgrow(?:ing)? up (?:their |our |my )?(children|kids)\b", r"bringing up \1", "Parents “bring up” or “raise” children; children “grow up”.")
choice(r"\b(don't|doesn't|didn't|can't|cannot)\s+(\w+)\s+(nothing|nobody|nowhere)\b", lambda m: f"{m[1]} {m[2]} " + {"nothing": "anything", "nobody": "anybody", "nowhere": "anywhere"}[m[3].lower()],
       "Standard English uses only one negative in a clause.")

# ------------------------------------------- further frequent learner errors
_CLOCK = r"(\d{1,2}(?::\d\d)?\s*(?:o'clock|a\.?m\b|p\.?m\b)|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+o'clock)"
_ONE_THING = r"(technology|education|traffic|money|pollution|smoking|advertising|information|unemployment|tourism|music|the internet|the government|this|that)"
prep(rf"\bin\s+{_CLOCK}", r"at \1", "Use “at” with clock times.")
prep(r"\bat ((?:19|20)\d\d)\b", r"in \1", "Use “in” with years.", not_after("metres", "meters", "feet", "remained", "stood", "peaked", "stable"))
rule(rf"\bone of (my|our|their|his|her|your)\s+({_SUPER})?({COUNT})\s+(?=\w+s\b)", lambda m: f"one of {m[1]} {m[2] or ''}{PLURALS[m[3].lower()]} ", NOUN,
     "“One of my…” is followed by a plural noun.")
rule(r"\b(a lot of|lots of|many|some|most|most of the|young|old|other|for|with|few)\s+peoples\b(?!['’]|\s+of\b)", r"\1 people", NOUN, "“People” is already plural.")
rule(r"\bthere\s+are\s+(a lot of|lots of|much|some|too much|so much)\s+(traffic|pollution|information|noise|money|advice|crime|work|food|water|homework|furniture|unemployment)\b",
     r"there is \1 \2", SVA, "Uncountable nouns take a singular verb.")
rule(r"\b(this|that)\s+(are|were)\s+(my|our|their|his|her|the|some|very|good|important|common|different)\b",
     lambda m: f"{ {'this': 'these', 'that': 'those'}[m[1].lower()]} {m[2]} {m[3]}", SVA, "Use “these” or “those” with a plural verb.",
     lambda m, t: _words_before(m, t, 1) == [])
rule(rf"(?:(?<=^)|(?<=[.!?,;]\s)|(?<=\bbecause\s)|(?<=\bbut\s)|(?<=\bthat\s)|(?<=\balthough\s))(?:the\s+)?{_ONE_THING}\s+(help|make|give|provide|allow|cause|affect|become|have|play|improve|need|bring|create|take|lead|do)\b",
     lambda m: f"{m[0][: len(m[0]) - len(m[2])]}{ {'affect': 'affects', 'lead': 'leads'}.get(m[2].lower()) or third(m[2].lower())}", SVA, "A singular or uncountable subject needs a verb with -s in the present simple.",
     lambda m, t: not (m[1].lower() in ("this", "that") and (m[2].lower() in ("help", "need", "play", "cause", "lead") or m[0].lower().startswith("the"))) and m[1].lower() != "that"
     and not (set(_words_before(m, t, 2)) & (AUXILIARIES | {"and"})))
rule(r"\bthe\s+(traffic|pollution|information|weather|food|air|news|government|internet|situation|problem)\s+(are|have)\s+(very|too|so|bad|good|terrible|heavy|useful|important|increased|become|improved|really|not|always|often)\b",
     lambda m: f"the {m[1]} {'is' if m[2].lower() == 'are' else 'has'} {m[3]}", SVA, "This subject is singular, so the verb is singular.",
     lambda m, t: not (set(_words_before(m, t, 3)) & (PREPOSITIONS | AUXILIARIES)))
rule(r"\b(the government|governments?|the state|society|schools?|companies|everyone|everybody|parents|people)\s+(must|should|can|could|may|might|will|would)\s+to\s+(\w+)", lookup(BASES, r"\1 \2 {x}", 3), MOD,
     "Modal verbs are followed by the base form without “to”.")
_FORMS = {form: base for base, forms in IRREGULAR.items() for form in forms if form != base} | {"was": "be", "been": "be"}
rule(r"\b(can|could|must|should|may|might|will|would|can't|cannot|won't|shouldn't|couldn't|wouldn't)\s+(spent|gone|done|taken|given|written|spoken|seen|been|chosen|thought|found|left|built|taught|brought|kept|told|eaten|known)\b",
     lookup(_FORMS, r"\1 {x}", 2), MOD, "Modal verbs are followed by the base form.", not_after("the", "political", "free", "own"))
rule(r"\b(I|we|he|she|they|people|parents|teachers)\s+(want|wants|wanted)\s+that\s+(I|we|he|she|they|you|people|children|students)\s+(\w+)",
     lambda m: (lambda v: f"{m[1]} {m[2]} { {'i': 'me', 'we': 'us', 'he': 'him', 'she': 'her', 'they': 'them'}.get(m[3].lower(), m[3])} to {v}" if v else None)(
         m[4].lower() if m[4].lower() in VERBS else THIRD_TO_BASE.get(m[4].lower()) or {"are": "be", "is": "be", "am": "be"}.get(m[4].lower())),
     GI, "The pattern is “want someone to do something”, without “that”.")
rule(r"\byesterday,?\s+(I|we|he|she|they|you)\s+(go|goes|see|come|eat|buy|make|take|meet|get|give|write|have|find)\b", lambda m: m[0][: len(m[0]) - len(m[2])] + IRREGULAR[THIRD_TO_BASE.get(m[2].lower(), m[2].lower())][0],
     "Past tenses", "A finished time such as “yesterday” needs the past simple.")
rule(r"\b(I|we|they|he|she)\s+(?:have|has)\s+(been|visited|gone|seen|met|bought|travelled|studied|worked|finished|started|graduated|moved)\b((?:(?!\b(?:since|who|which|that|where|when|than|until|I|you|he|she|we|they)\b)[\w' ]){0,40}?)\s+(yesterday|last (?:year|week|month|summer|winter|night)|(?:\w+) (?:years?|months?|weeks?|days?) ago|in (?:19|20)\d\d)\b",
     lambda m: f"{m[1]} " + ({"been": "were" if m[1].lower() in ("we", "they") else "was", "gone": "went", "seen": "saw", "met": "met", "bought": "bought"}.get(m[2].lower(), m[2])) + f"{m[3]} {m[4]}",
     PERF, "With a finished time such as “yesterday” or “two years ago”, use the past simple.")
rule(r"\bI(?:'m| am)\s+(\w+ing)\b((?:(?!who|that|because|but|and)[\w\s'])*?)\s+since\s+(\w+ (?:years|months|weeks|days|hours))\b", r"I have been \1\2 for \3", PERF,
     "Use the present perfect continuous with “for” + a length of time; “since” is followed by a starting point.")
rule(r"\b(have|has)\s+(\w+ed|been|had|known|\w+ing)\b((?:(?!ago)[\w' ]){0,40}?)\s+since\s+((?:one|two|three|four|five|six|seven|eight|nine|ten|many|several|\d+) (?:years|months|weeks|days|hours))\b(?!\s+ago)", r"\1 \2\3 for \4", PERF,
     "“For” is followed by a length of time, “since” by a starting point.")
rule(r"\bMe and (my \w+)\b", r"\1 and I", "Word order", "As the subject, say “my friend and I”.", lambda m, t: _words_before(m, t, 1) == [], case=True)
_ER = {"tall": "taller", "short": "shorter", "old": "older", "young": "younger", "small": "smaller", "large": "larger", "high": "higher", "low": "lower", "long": "longer", "hard": "harder", "warm": "warmer",
       "cold": "colder", "hot": "hotter", "rich": "richer", "poor": "poorer", "busy": "busier", "clean": "cleaner", "quiet": "quieter", "slow": "slower", "near": "nearer", "new": "newer", "nice": "nicer", "good": "better", "bad": "worse", "early": "earlier", "heavy": "heavier"}
rule(r"\bmore\s+(" + "|".join(_ER) + r")\s+(than)\b", lookup(_ER, r"{x} \2", 1), "Comparatives", "Short adjectives form the comparative with -er, and good/bad are irregular.")
rule(r"\b(is|are|was|were)\s+most\s+(beautiful|important|popular|expensive|interesting|famous|difficult|dangerous|useful|effective|common|developed)\s+(\w+\s+)?(in|of)\s+(the|my|our)\b(?=\s+(?:world|country|city|region|area|town|village|class|family|group|year)\b)",
     lambda m: f"{m[1]} the most {m[2]} {m[3] or ''}{m[4]} {m[5]}", ART, "The superlative takes “the”.")
rule(r"\b(more\s+(?:expensive|important|interesting|difficult|beautiful|comfortable|popular|useful|dangerous|convenient|effective|modern))\s+then\b", r"\1 than", "Comparatives", "Comparisons use “than”; “then” refers to time.")

_PLURAL_NOUNS = "|".join(sorted((set(PLURALS.values()) | {"pupils", "adults", "kids", "customers", "scientists", "researchers", "citizens", "teenagers", "doctors", "drivers", "phones", "computers", "houses", "prices"})
                                - {"years", "months", "weeks", "days", "hours", "minutes", "lessons", "exams", "sports", "messages", "animals", "people", "children", "men", "women"}, key=len, reverse=True))
rule(rf"\b({_PLURAL_NOUNS})\s+(is|was|has|does)\b(?!\s+(?:what|why|how|where|when|that)\b)", lambda m: f"{m[1]} " + {"is": "are", "was": "were", "has": "have", "does": "do"}[m[2].lower()], SVA,
     "A plural subject takes a plural verb.", lambda m, t: subject_position(m, t) and not (set(_words_before(m, t, 6)) & {"having", "number", "one", "each", "every", "neither", "either", "want", "need", "helps", "that", "which", "who", "what", "and", "or", "a", "an"}))
rule(rf"\band\s+({PEOPLE})\s+(is|was|has)\b", lambda m: f"and {m[1]} " + {"is": "are", "was": "were", "has": "have"}[m[2].lower()], SVA, "“People” and other plural nouns take a plural verb.",
     lambda m, t: not (set(_words_before(m, t, 8)) & (PREPOSITIONS | {"people", "adults", "gap"})) and not any(w.endswith(("ing", "s")) and w not in ("is", "was", "has", "this") for w in _words_before(m, t, 3)))
rule(r"\b(this|that|it)\s+(are|were)\s+(an?|the|not|very|really|also|so|too)\b", lambda m: f"{m[1]} {'is' if m[2].lower() == 'are' else 'was'} {m[3]}", SVA, "“This”, “that” and “it” take a singular verb.",
     lambda m, t: _words_before(m, t, 1) == [] or _words_before(m, t, 1)[-1] in ("because", "and", "but", "think", "so", "although", "when"))
rule(rf"(?:(?<=^)|(?<=[.!?,;]\s)|(?<=\bbecause\s)|(?<=\bbut\s)|(?<=\bthat\s)|(?<=\balthough\s))(?:the\s+)?(homework|{_ONE_THING[1:-1].replace('|this|that', '')})\s+(do not|don't)\b", lambda m: m[0][: len(m[0]) - len(m[2])] + "does not", SVA,
     "A singular or uncountable subject takes “does not”.")
rule(r"\bmany\s+(?:researchs|researches)\s+(show|prove|suggest|indicate|say)\b", lambda m: f"a lot of research {third(m[1].lower())}", NOUN, "“Research” is uncountable: say “a lot of research shows” or “many studies show”.")
_ADJ = "beautiful|big|small|good|great|nice|old|new|modern|important|serious|difficult|interesting|popular|famous|large|useful|bad|common|huge|real|quiet|busy|friendly|crowded|wonderful|different"
_ONE_NOUN = "city|country|problem|place|thing|person|man|woman|friend|teacher|book|film|subject|sport|language|village|town|university|school|idea|job|skill|building|park|part|topic|question|reason|way|factor|advantage|disadvantage|experience|decision|opportunity|family|hobby|activity"
rule(rf"\b(is|was|it's|become|becomes|became)\s+((?:very|really|quite|such|extremely)\s+)?({_ADJ})\s+({_ONE_NOUN})(?=\s*(?:[.,;:!?)]|$)|\s+(?:and|but|for|because|in|of|that|which|who|where|with|to|when)\b)",
     lambda m: f"{m[1]} " + (f"such {'an' if m[3][0].lower() in 'aeiou' and m[3].lower() != 'useful' else 'a'} {m[3]} {m[4]}" if (m[2] or "").strip().lower() == "such"
                             else f"{'an' if (m[2] or m[3])[0].lower() in 'aeiou' and not (m[2] or m[3]).lower().startswith('useful') else 'a'} {m[2] or ''}{m[3]} {m[4]}"), ART,
     "A singular countable noun needs an article: “a very beautiful city”.", lambda m, t: not re.search(r"\b(?:is|was)\s+(?:my|our|the)\b", m[0], re.I))

# ----------------------------------------------------- written work only
rule(r"\bi\b(?!\.e|['’]?\.)", "I", "Punctuation", "The pronoun “I” is always a capital letter.", written_only=True, case=True)
rule(r"(?:(?<=^)|(?<=[.!?]\s))(Moreover|Furthermore|Nevertheless|On the other hand|In conclusion|For example|For instance|Consequently|In addition(?! to)|As a result(?! of)|However(?! (?:\w+ly|hard|much|many|good|small|large|difficult|long)))\s+(?!,)(?=\w)",
     r"\1, ", "Punctuation", "Put a comma after an introductory linking expression.", written_only=True, case=True)
rule(r"([a-z]{2,}),\s+(however|moreover|furthermore|nevertheless|consequently)\s+(the|it|they|this|there|we|I|he|she|many|some|people)\b", r"\1; \2, \3", "Punctuation",
     "Two full sentences cannot be joined with a comma and a linking adverb; use a full stop or semicolon.", written_only=True)
rule(r"\b(?!(?:had|that|is|very|really|bye|so|no|do|one|two|three|four|five|six|seven|eight|nine|zero|oh|double)\b)(\w{2,})\s+\1\b", r"\1", WC, "The word is repeated.", written_only=True)


_VOWEL_SOUNDS = tuple("aeiouæɑɒɔəɛɜɪʊʌ")


def _article_sound(text: str) -> list[dict]:
    """a/an chosen by the pronouncing dictionary, so “an hour” and “a university” are handled correctly."""
    found = []
    for m in re.finditer(r"\b(a|an)\s+([a-z]{3,})\b", text):
        ipa = dictionary.pronunciation(m[2])
        if not ipa or m[2].startswith("hist"):
            continue
        needs_an = ipa.lstrip("/ˈˌ").startswith(_VOWEL_SOUNDS)
        if needs_an != (m[1] == "an"):
            found.append({"start": m.start(), "end": m.end(), "original": m[0], "corrected": f"{'an' if needs_an else 'a'} {m[2]}", "category": ART,
                          "explanation": "Use “an” before a vowel sound and “a” before a consonant sound."})
    return found


def _match_case(original: str, corrected: str) -> str:
    if original[:1].isupper() and corrected[:1].islower():
        return corrected[0].upper() + corrected[1:]
    return corrected


def check(text: str, *, spoken: bool = False) -> list[dict]:
    """Non-overlapping findings ordered by position."""
    clean = text.replace("’", "'")  # same length, so positions stay valid
    found: list[dict] = _article_sound(clean)
    for r in RULES:
        if spoken and r.written_only:
            continue
        for m in r.pattern.finditer(clean):
            if r.guard and not r.guard(m, clean):
                continue
            corrected = r.fix(m) if callable(r.fix) else m.expand(r.fix)
            if corrected is None:
                continue
            corrected = _match_case(m[0], re.sub(r" {2,}", " ", corrected))
            if corrected.strip() == m[0].strip():
                continue
            found.append({"start": m.start(), "end": m.end(), "original": m[0].strip(), "corrected": corrected.strip(), "category": r.category, "explanation": r.why})
    found.sort(key=lambda f: (f["start"], -(f["end"] - f["start"])))
    result, last = [], -1
    for item in found:
        if item["start"] >= last:
            result.append(item)
            last = item["end"]
    return result


def apply_corrections(text: str, findings: list[dict]) -> str:
    out, at = [], 0
    for f in findings:
        raw = text[f["start"]:f["end"]]
        lead, trail = raw[: len(raw) - len(raw.lstrip())], raw[len(raw.rstrip()):]
        out += [text[at:f["start"]], lead, f["corrected"], trail]
        at = f["end"]
    return "".join(out) + text[at:]
