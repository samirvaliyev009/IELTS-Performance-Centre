import pytest

from app.services import dictionary, local_analysis, marking, scoring, srs
from app.services.activity import streaks


@pytest.mark.parametrize("skill, raw, kind, band", [
    ("listening", 40, "academic", 9), ("listening", 32, "academic", 7.5), ("listening", 30, "academic", 7), ("listening", 0, "academic", 0),
    ("reading", 33, "academic", 7.5), ("reading", 30, "academic", 7), ("reading", 23, "academic", 6), ("reading", 34, "general", 7), ("reading", 40, "general", 9), ("reading", 39, "general", 8.5)])
def test_raw_scores(skill, raw, kind, band):
    assert scoring.raw_to_band(skill, raw, kind) == band


def test_raw_score_is_monotonic_and_bounded():
    for skill, kind in (("listening", "academic"), ("reading", "academic"), ("reading", "general")):
        bands = [scoring.raw_to_band(skill, r, kind) for r in range(41)]
        assert bands == sorted(bands) and bands[0] == 0 and bands[-1] == 9
    with pytest.raises(ValueError):
        scoring.raw_to_band("reading", 41)


@pytest.mark.parametrize("scores, overall", [((6.5, 6.5, 5.0, 7.0), 6.5), ((4.0, 3.5, 4.0, 4.0), 4.0), ((6.5, 6.5, 5.5, 6.0), 6.0), ((7.5, 7.5, 7.0, 7.0), 7.5), ((7.0, 7.0, 7.0, 7.5), 7.0)])
def test_overall_band_uses_official_rounding(scores, overall):
    assert scoring.overall_band(*scores) == overall


def test_writing_task_two_counts_double():
    assert scoring.writing_band(6.0, 7.0) == 6.5
    assert scoring.writing_band(7.0, 6.0) == 6.0
    assert scoring.writing_band(None, 7) is None


@pytest.mark.parametrize("kind, given, accepted, ok", [
    ("form_completion", " the Garden Room ", ["garden room"], True), ("form_completion", "£12.50", ["12.50"], True), ("form_completion", "1,200", ["1200"], True), ("form_completion", "7.30 pm", ["7.30pm"], True),
    ("note_completion", "twenty eight", ["28", "twenty-eight"], True), ("note_completion", "", ["x"], False), ("true_false_not_given", "ng", ["NOT GIVEN"], True), ("true_false_not_given", "TRUE", ["FALSE"], False),
    ("matching_headings", "IV", ["iv"], True), ("multiple_choice", "b", ["B"], True), ("short_answer", "syllable", ["syllables"], False)])
def test_answer_marking(kind, given, accepted, ok):
    assert marking.is_correct(kind, given, accepted) is ok


def test_grammar_marking_is_strict_only_about_punctuation_exercises():
    assert marking.check_exercise("articles", "correction", "He is teacher.", ["He is a teacher."], "he is a teacher")
    assert marking.check_exercise("conditionals", "gap", "I ___ go.", ["would not"], "wouldn't")
    prompt, answer = "It was late, however we stayed.", "It was late; however, we stayed."
    assert not marking.check_exercise("conjunctions", "correction", prompt, [answer], prompt)
    assert marking.check_exercise("conjunctions", "correction", prompt, [answer], answer)
    assert not marking.check_exercise("punctuation", "correction", "its late", ["It's late."], "its late.")


def test_spaced_repetition_ladder():
    ladder = [1, 3, 7, 14, 30, 60]
    assert srs.next_step(0, "good", ladder) == (1, 1)
    assert srs.next_step(1, "good", ladder) == (2, 3)
    assert srs.next_step(1, "easy", ladder) == (3, 7)
    assert srs.next_step(6, "good", ladder) == (6, 60)
    assert srs.next_step(4, "hard", ladder) == (4, 8)
    assert srs.next_step(5, "again", ladder) == (0, 0)


def test_streaks():
    from datetime import date, timedelta
    day = date(2026, 3, 10)
    days = {day - timedelta(days=i) for i in (1, 2, 3, 6, 7)}
    assert streaks(days, day) == {"current": 3, "longest": 3, "active_today": False}
    assert streaks(days | {day}, day)["current"] == 4
    assert streaks(set(), day) == {"current": 0, "longest": 0, "active_today": False}


def test_impossible_speed_is_not_scored():
    text = "I would like to talk about cooking, which I learned from my grandmother when I was a child. " * 8
    metrics = {"pause_count": 1, "long_pause_count": 0, "longest_pause": 0.5, "silence_ratio": 0.1}
    result = local_analysis.assess_speaking([{"part": 2, "question": "Describe a useful skill.", "transcript": text, "duration": 4.0, "metrics": metrics}])
    assert result["criteria"]["fluency_coherence"]["band"] is None
    assert result["statistics"]["words_per_minute"] is None
    assert "cook" in [r["word"] for r in result["vocabulary"]["repeated"]]


def test_base_forms():
    pairs = """cooking cook, cared care, hoping hope, hopping hop, planned plan, studies study, studied study, used use, using use, noted note, learned learn,
        writing write, running run, adding add, telling tell, visited visit, opening open, reading read, leaving leave, raising raise, changed change,
        cities city, movies movie, buses bus, houses house, boxes box, watches watch, classes class, goes go, agreed agree, seeing see, playing play,
        travelling travel, organised organise, happier happy, dances dance, believed believe, increased increase, waiting wait, stopped stop, lived live,
        early early, family family, number number, only only, thing thing, morning morning, evening evening, need need, bus bus, news news, class class,
        analysis analysis, physics physics, later later, summer summer, string string, bed bed, different different, speed speed, business business"""
    wrong = {form: dictionary.base_form(form) for form, base in (pair.split() for pair in pairs.split(",")) if dictionary.base_form(form) != base}
    assert not wrong
    assert dictionary.lookup("buses")["word"] == "bus"


def test_weak_phrases_have_a_list_of_alternatives():
    text = ". ".join(f"It was {phrase} for me" for phrase in local_analysis.PHRASE_UPGRADES)
    found = [w for start in range(0, len(text), 200) for w in local_analysis.vocabulary_profile(text[start:start + 260])["weak_phrases"]]
    assert len(found) > 10 and all(isinstance(w["alternatives"], list) and all(a and " / " not in a for a in w["alternatives"]) for w in found)
    assert all(isinstance(v, list) for v in local_analysis.OVERUSED.values())
