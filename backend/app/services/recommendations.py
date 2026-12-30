"""Recommendations are derived only from stored results; every one states the evidence behind it."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import GrammarTopic, MockExamination, PerformanceHistory, User, utcnow
from . import activity
from .clock import today
from .grammar_rules import CATEGORIES
from .performance import SKILLS, estimates
from .wording import plural

CRITERIA = {"fluency_coherence": "Fluency and Coherence", "lexical_resource": "Lexical Resource", "grammatical_range": "Grammatical Range and Accuracy",
            "task_achievement": "Task Response", "coherence_cohesion": "Coherence and Cohesion", "pronunciation": "Pronunciation"}
SPEAKING_ADVICE = {
    "fluency_coherence": ("Record one Part 2 answer and keep talking for the full two minutes", "/speaking/part2", 15),
    "lexical_resource": ("Answer two Part 3 questions with topic collocations from your vocabulary list", "/speaking/part3", 20),
    "grammatical_range": ("Record four Part 1 answers, each with one complex sentence", "/speaking/part1", 15),
}
WRITING_ADVICE = {
    "task_achievement": ("Write one Task 2 essay with a clear position and one specific example in each body paragraph", "/writing/task2", 40),
    "coherence_cohesion": ("Plan and write one Task 2 essay with one central idea per paragraph", "/writing/task2", 40),
    "lexical_resource": ("Rewrite a paragraph of your last essay with precise collocations", "/writing/history", 20),
    "grammatical_range": ("Write one Task 2 essay and keep five minutes to correct your usual mistakes", "/writing/task2", 45),
}
FIRST_STEP = {"speaking": ("Record a Part 2 answer to get your first speaking estimate", "/speaking/part2", 15), "writing": ("Write a timed Task 2 essay to get your first writing estimate", "/writing/task2", 40),
              "listening": ("Take a full listening test to get your first listening band", "/listening", 35), "reading": ("Take a full reading test to get your first reading band", "/reading", 60)}


def label(question_type: str) -> str:
    return {"true_false_not_given": "True / False / Not Given", "yes_no_not_given": "Yes / No / Not Given"}.get(question_type, question_type.replace("_", " "))


def build(db: Session, user: User, limit: int = 6) -> list[dict]:
    items: list[dict] = []
    now, settings = utcnow(), user.settings
    month = now - timedelta(days=30)

    def add(priority: float, skill: str, title: str, reason: str, link: str, minutes: int) -> None:
        items.append({"priority": priority, "skill": skill, "title": title, "reason": reason, "link": link, "minutes": minutes})

    errors = activity.error_counts(db, user.id, month)
    titles = dict(db.execute(select(GrammarTopic.slug, GrammarTopic.title)).all())
    for rank, (category, count) in enumerate(((c, n) for c, n in errors.most_common() if n >= 3 and CATEGORIES.get(c)), 0):
        if rank == 2:
            break
        slug = CATEGORIES[category]
        kind = "advanced sentence transformation exercises" if slug in ("complex-sentences", "conjunctions", "relative-clauses", "conditionals") else f"exercises on {titles.get(slug, category).lower()}"
        add(90 - rank * 12 + min(count, 10), "grammar", f"Complete 10 {kind} today",
            f"You frequently make errors with {category.lower()}: {count} in your assessed answers of the last 30 days.", f"/grammar/{slug}?practice=10", 15)

    current = estimates(db, user.id)["skills"]
    targets = {s: getattr(settings, f"target_{s}") for s in SKILLS}
    gaps = sorted(((targets[s] - current[s]["band"], s) for s in SKILLS if current[s]["band"] is not None), reverse=True)
    if gaps and gaps[0][0] > 0:
        gap, skill = gaps[0]
        reason = f"{skill.capitalize()} is furthest from its target: estimated {current[skill]['band']}, target {targets[skill]}."
        if skill in ("speaking", "writing"):
            rows = db.scalars(select(PerformanceHistory.details).where(PerformanceHistory.user_id == user.id, PerformanceHistory.skill == skill).order_by(PerformanceHistory.recorded_at.desc()).limit(5)).all()
            sums: dict[str, list[float]] = {}
            for row in rows:
                for key, band in (row.get("criteria") or {}).items():
                    if band is not None:
                        sums.setdefault(key, []).append(band)
            advice = SPEAKING_ADVICE if skill == "speaking" else WRITING_ADVICE
            weakest = min((k for k in sums if k in advice), key=lambda k: sum(sums[k]) / len(sums[k]), default=None)
            title, link, minutes = advice[weakest or next(iter(advice))]
            if weakest:
                reason += f" Your weakest criterion is {CRITERIA[weakest]}."
            add(85 + gap * 4, skill, title, reason, link, minutes)
        else:
            add(85 + gap * 4, skill, f"Do one {skill} section in practice mode and read every explanation", reason, f"/{skill}", 25)

    for skill in ("reading", "listening"):
        weak = next((t for t in activity.question_types(db, user.id, skill) if t["answered"] >= 5 and t["accuracy"] < 0.7), None)
        if weak:
            add(74 + (0.7 - weak["accuracy"]) * 20, skill, f"Practise {label(weak['type'])} questions in {skill}",
                f"You answered {weak['correct']} of {weak['answered']} such questions correctly ({weak['accuracy']:.0%}).", f"/{skill}", 20)

    vocabulary = activity.vocabulary_today(db, user.id)
    if vocabulary["due"]:
        add(70 + min(vocabulary["due"], 40) / 4, "vocabulary", f"Review {min(vocabulary['due'], settings.daily_review_words)} vocabulary cards", f"{plural(vocabulary['due'], 'card')} {'is' if vocabulary['due'] == 1 else 'are'} due today.", "/vocabulary/practice", 10)
    elif vocabulary["unseen"] and vocabulary["new_today"] < settings.daily_new_words:
        add(58, "vocabulary", f"Learn {settings.daily_new_words - vocabulary['new_today']} new words", f"{vocabulary['unseen']} words in your list have not been studied yet.", "/vocabulary/practice?new=1", 10)

    speech = db.scalars(select(PerformanceHistory.details).where(PerformanceHistory.user_id == user.id, PerformanceHistory.source_type == "speaking_answer").order_by(PerformanceHistory.recorded_at.desc()).limit(6)).all()
    spoken = [d for d in speech if d.get("wpm") and d.get("words")]
    if len(spoken) >= 2:
        fillers = sum(d["fillers"] or 0 for d in spoken) * 100 / sum(d["words"] for d in spoken)
        speed = sum(d["wpm"] for d in spoken) / len(spoken)
        if fillers > 5:
            add(76, "speaking", "Record one answer and replace every filler with a short pause", f"Your last recordings contain about {fillers:.0f} fillers per 100 words.", "/speaking/part1", 10)
        elif speed < 95:
            add(76, "speaking", "Shadow a model answer, then record your own version", f"Your average speed is {speed:.0f} words per minute; 120–160 is comfortable for most listeners.", "/speaking/pronunciation", 15)

    for topic in activity.grammar_topics(db, user.id):
        if topic["answered"] >= 8 and topic["accuracy"] < 0.7:
            add(66, "grammar", f"Repeat the unit “{topic['title']}”", f"Your accuracy in this unit is {topic['accuracy']:.0%} over {topic['answered']} exercises.", f"/grammar/{topic['slug']}", 15)
            break

    for skill in SKILLS:
        if current[skill]["band"] is None:
            title, link, minutes = FIRST_STEP[skill]
            add(60 + (4 if skill == "speaking" else 0), skill, title, f"There is no {skill} result yet, so your overall band cannot be estimated.", link, minutes)

    if settings.exam_date and 0 < (settings.exam_date - today()).days <= 60:
        last = db.scalar(select(func.max(MockExamination.completed_at)).where(MockExamination.user_id == user.id, MockExamination.status == "completed", MockExamination.deleted_at.is_(None)))
        if last is None or last < now - timedelta(days=14):
            add(72, "mock", "Take a full mock exam under timed conditions", f"Your exam is in {(settings.exam_date - today()).days} days and you have no mock result from the last two weeks.", "/mock-exams", 170)

    seen, result = set(), []
    for item in sorted(items, key=lambda i: -i["priority"]):
        if item["link"] in seen:
            continue
        seen.add(item["link"])
        result.append({k: v for k, v in item.items() if k != "priority"})
    return result[:limit]
