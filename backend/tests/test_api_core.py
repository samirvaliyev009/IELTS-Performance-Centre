"""Accounts, settings, speaking, writing, vocabulary, grammar, planner, analytics, recycle bin and export."""
import json
import struct
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

ESSAY = """Some people argue that governments should invest in public transport rather than new roads. I completely agree with this view because buses and trains move far more people and cause less pollution.

The main reason is efficiency. A single train can carry hundreds of passengers, whereas the same number of drivers would fill several kilometres of road. For example, when Seville opened its metro, traffic in the centre fell noticeably. As a result, journeys became quicker even for those who still had to drive.

In addition, better public transport is fairer. Many people, such as students and older residents, cannot afford a car, so they depend on buses to reach schools and hospitals. If services are frequent, these groups can take part in city life. New roads, on the other hand, mainly help people who are already mobile.

In conclusion, although roads must be maintained, I believe that public money should be spent on buses and trains, which benefit more people and protect the environment."""


# --------------------------------------------------------------- accounts
def test_requests_need_a_session(app):
    anonymous = TestClient(app.app)
    for path in ("/api/dashboard", "/api/speaking/topics", "/api/vocabulary", "/api/data/backups", "/api/settings", "/api/listening/audio/listening-1-s1.mp3"):
        assert anonymous.get(path).status_code == 401


def test_register_login_logout(app):
    c = TestClient(app.app)
    assert c.post("/api/auth/register", json={"username": "ab", "display_name": "A", "password": "12345678"}).status_code == 422
    assert c.post("/api/auth/register", json={"username": "short-pw", "display_name": "A", "password": "123"}).status_code == 422
    assert c.post("/api/auth/register", json={"username": "Login-User", "display_name": "A", "password": "12345678"}).status_code == 201
    assert c.post("/api/auth/register", json={"username": "login-user", "display_name": "B", "password": "12345678"}).status_code == 409
    cookie = c.cookies.jar._cookies["testserver.local"]["/"]["ielts_session"]
    assert cookie.has_nonstandard_attr("HttpOnly")
    c.post("/api/auth/logout")
    assert c.get("/api/auth/me").status_code == 401
    assert c.post("/api/auth/login", json={"username": "login-user", "password": "wrong"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "LOGIN-USER", "password": "12345678"}).status_code == 200
    assert c.post("/api/auth/password", json={"current_password": "no", "new_password": "abcdefgh"}).status_code == 400
    other = TestClient(app.app)
    other.post("/api/auth/login", json={"username": "login-user", "password": "12345678"})
    assert c.post("/api/auth/password", json={"current_password": "12345678", "new_password": "abcdefgh"}).status_code == 200
    assert c.get("/api/auth/me").status_code == 200 and other.get("/api/auth/me").status_code == 401


def test_login_is_throttled(app):
    c = TestClient(app.app)
    codes = [c.post("/api/auth/login", json={"username": "nobody-here", "password": "x"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_password_is_hashed(client, db):
    from sqlalchemy import text
    hashed = db.execute(text("SELECT password_hash FROM users WHERE username = 'user-api_core'")).scalar_one()
    assert hashed.startswith("$argon2id$")


def test_foreign_origin_and_host_are_refused(client):
    assert client.post("/api/study/heartbeat", json={"skill": "grammar", "seconds": 5}, headers={"origin": "http://evil.example"}).status_code == 403
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/nothing-here").status_code == 404


# --------------------------------------------------------------- settings
def test_settings_and_secret_handling(client, db):
    exam = (date.today() + timedelta(days=40)).isoformat()
    r = client.patch("/api/settings", json={"target_speaking": 8, "exam_date": exam, "daily_study_minutes": 60, "theme": "dark", "srs_intervals": [1, 2, 5, 10]})
    assert r.status_code == 200 and r.json()["target_speaking"] == 8 and r.json()["exam_date"] == exam
    for bad in ({"target_speaking": 7.3}, {"srs_intervals": [3, 1, 2]}, {"ai_base_url": "ftp://x"}, {"theme": "pink"}, {"unknown": 1}, {"exam_date": "2020-01-01"}):
        assert client.patch("/api/settings", json=bad).status_code == 422, bad
    r = client.patch("/api/settings", json={"ai_provider": "anthropic", "ai_api_key": "secret-key-value-1234"})
    assert r.json()["ai_api_key"] == {"configured": True, "hint": "…1234", "unreadable": False}
    assert "secret-key-value" not in r.text and "secret-key-value" not in client.get("/api/settings").text
    from sqlalchemy import text
    assert "secret-key-value" not in json.dumps([dict(row._mapping) for row in db.execute(text("SELECT ai_api_key_encrypted FROM user_settings"))])
    # changing the address must never send the stored key somewhere else
    r = client.patch("/api/settings", json={"ai_provider": "openai", "ai_base_url": "http://127.0.0.1:1/v1", "ai_model": "m"})
    assert r.json()["ai_api_key"]["configured"] is False
    client.patch("/api/settings", json={"ai_provider": "none", "theme": "light", "srs_intervals": [1, 3, 7, 14, 30, 60]})


def test_ai_features_explain_missing_configuration(client):
    for path, body in (("/api/speaking/generate", {"part": 1}), ("/api/writing/generate", {"task": 2, "category": "Opinion essay"}), ("/api/reading/generate", {"ielts_type": "academic"}),
                       ("/api/grammar/topics/articles/generate", {}), ("/api/vocabulary/enrich", {"word": "vital"}), ("/api/settings/test-ai", None)):
        r = client.post(path, json=body)
        assert r.status_code == 409 and r.json()["code"] == "not_configured", path


# --------------------------------------------------------------- speaking
def test_speaking_part_one_flow(client):
    topics = client.get("/api/speaking/topics").json()
    assert len(topics) == 18 and all(t["questions"] == 6 for t in topics)
    question = client.get("/api/speaking/questions", params={"part": 1, "topic": topics[0]["topic"]}).json()[0]
    assert "model_answer" not in question
    assert len(client.get(f"/api/speaking/questions/{question['id']}/model").json()["model_answer"]) > 50
    answer = client.post("/api/speaking/answers", json={"question_id": question["id"]}).json()
    assert client.get(f"/api/speaking/drafts/{question['id']}").json() is None  # nothing typed yet
    assert client.post(f"/api/speaking/answers/{answer['id']}/assess", json={}).status_code == 422
    client.patch(f"/api/speaking/answers/{answer['id']}", json={"transcript": "I am agree that people has many reasons to like my city, because there is many parks. I very like walking there with my friends."})
    assert client.get(f"/api/speaking/drafts/{question['id']}").json()["id"] == answer["id"]
    result = client.post(f"/api/speaking/answers/{answer['id']}/assess", json={}).json()["assessment"]
    assert result["method"] == "local" and result["pronunciation"] is None and result["fluency_coherence"] is None
    assert {n["criterion"] for n in result["details"]["not_assessed"]} == {"pronunciation", "fluency_coherence"}
    assert result["overall"] is not None and result["overall"] <= 7
    assert {"I agree", "people have", "there are many", "I really like"} <= {e["corrected"] for e in result["details"]["errors"]}
    errors = client.get("/api/grammar/errors").json()
    assert errors["total"] == 4
    client.post(f"/api/speaking/answers/{answer['id']}/assess", json={"method": "local"})
    assert [e["occurrences"] for e in client.get("/api/grammar/errors").json()["items"]] == [1, 1, 1, 1]  # re-assessing is not a repeat
    assert client.post(f"/api/speaking/answers/{answer['id']}/assess", json={"method": "ai"}).status_code == 409


def test_recording_lifecycle(client):
    card = client.get("/api/speaking/questions", params={"part": 2}).json()[0]
    assert len(client.get("/api/speaking/questions", params={"part": 3, "parent_id": card["id"]}).json()) == 5
    answer = client.post("/api/speaking/answers", json={"question_id": card["id"], "input_mode": "recorded"}).json()
    assert client.post("/api/speaking/recordings", json={"answer_id": answer["id"], "mime_type": "text/html"}).status_code == 415
    rec = client.post("/api/speaking/recordings", json={"answer_id": answer["id"], "mime_type": "audio/webm;codecs=opus"}).json()
    url = f"/api/speaking/recordings/{rec['id']}"
    assert client.put(f"{url}/chunk", params={"offset": 0, "seconds": 5}, content=b"a" * 100).json() == {"size": 100}
    assert client.put(f"{url}/chunk", params={"offset": 100, "seconds": 10}, content=b"b" * 50).json() == {"size": 150}
    assert client.put(f"{url}/chunk", params={"offset": 100, "seconds": 10}, content=b"c" * 50).json() == {"size": 150}  # retry
    assert client.put(f"{url}/chunk", params={"offset": 999, "seconds": 10}, content=b"x").status_code == 409
    waiting = client.get("/api/speaking/recordings/recoverable").json()
    assert [w["id"] for w in waiting] == [rec["id"]] and waiting[0]["question"] == card["question"]
    metrics = {"pause_count": 9, "long_pause_count": 2, "longest_pause": 1.4, "silence_ratio": 0.18, "mean_pause": 0.6, "evil": "x"}
    done = client.post(f"{url}/finish", data={"duration": 100, "metrics": json.dumps(metrics)}, files={"file": ("a.webm", b"z" * 400, "audio/webm")})
    assert done.status_code == 200 and done.json()["status"] == "saved" and "evil" not in done.json()["audio_metrics"]
    assert client.get(f"{url}/audio").content == b"z" * 400
    part = client.get(f"{url}/audio", headers={"Range": "bytes=0-9"})
    assert part.status_code == 206 and len(part.content) == 10
    text = client.get(f"/api/speaking/questions/{card['id']}/model").json()["model_answer"]
    client.patch(f"/api/speaking/answers/{answer['id']}", json={"transcript": text})
    result = client.post(f"/api/speaking/answers/{answer['id']}/assess", json={}).json()
    assert result["assessment"]["fluency_coherence"] is not None and result["assessment"]["pronunciation"] is None
    assert result["statistics"]["words_per_minute"] > 100 and result["assessment"]["details"]["statistics"]["long_pause_count"] == 2
    assert client.post(f"{url}/transcribe").status_code == 409  # browser transcription is selected
    assert client.post(f"/api/speaking/answers/{answer['id']}/pronunciation", files={"wav": ("a.wav", b"RIFF" + struct.pack("<I", 36) + b"WAVE" + b"0" * 40)}).status_code == 409
    empty = client.post("/api/speaking/recordings", json={"answer_id": answer["id"], "mime_type": "audio/webm"}).json()
    assert client.post(f"/api/speaking/recordings/{empty['id']}/finish", data={"duration": 1}).status_code == 422
    assert client.get("/api/speaking/answers", params={"part": 2}).json()["total"] == 1


def test_other_learners_cannot_read_my_data(app, client):
    other = TestClient(app.app)
    other.post("/api/auth/register", json={"username": "other-one", "display_name": "O", "password": "12345678"})
    mine = client.get("/api/speaking/answers").json()["items"][0]
    assert other.get(f"/api/speaking/answers/{mine['id']}").status_code == 404
    assert other.get(f"/api/speaking/recordings/{client.get('/api/speaking/recordings').json()[0]['id']}/audio").status_code == 404
    assert other.get("/api/grammar/errors").json()["total"] == 0
    assert not any(line in other.get("/api/data/export").text for line in ("I very like", "user-api_core"))


# ---------------------------------------------------------------- writing
def test_writing_flow(client):
    question = client.get("/api/writing/questions", params={"task": 2, "category": "Opinion essay"}).json()[0]
    a = client.post("/api/writing/answers", json={"question_id": question["id"]}).json()
    save = client.patch(f"/api/writing/answers/{a['id']}", json={"text": ESSAY, "time_spent_seconds": 60, "revision": 0}).json()
    assert save["revision"] == 1 and 140 < save["word_count"] < 200
    assert client.patch(f"/api/writing/answers/{a['id']}", json={"text": "old window", "time_spent_seconds": 1, "revision": 0}).status_code == 409
    assert client.post("/api/writing/answers", json={"question_id": question["id"]}).json()["text"] == ESSAY  # the draft is continued
    done = client.post(f"/api/writing/answers/{a['id']}/submit", json={}).json()
    details = done["assessment"]["details"]
    assert done["status"] == "assessed" and set(details["criteria"]) == {"task_achievement", "coherence_cohesion", "lexical_resource", "grammatical_range"}
    assert any("requires at least 250" in w for w in details["weaknesses"]) and done["assessment"]["task_achievement"] <= 5
    assert client.patch(f"/api/writing/answers/{a['id']}", json={"text": "x", "time_spent_seconds": 1, "revision": 5}).status_code == 409
    again = client.post(f"/api/writing/answers/{a['id']}/revise").json()
    assert again["id"] != a["id"] and again["text"] == ESSAY and again["status"] == "draft"
    assert client.post(f"/api/writing/answers/{again['id']}/submit", json={"method": "local"}).status_code == 200
    history = client.get("/api/writing/answers", params={"task": 2}).json()
    assert history["total"] == 2 and "text" not in history["items"][0]
    model = client.get(f"/api/writing/questions/{question['id']}/model").json()
    assert 270 <= model["words"] <= 290 and model["vocabulary"]


def test_writing_question_bank(client):
    academic = client.get("/api/writing/questions", params={"task": 1, "ielts_type": "academic"}).json()
    assert {q["category"] for q in academic} == {"Line graph", "Bar chart", "Pie chart", "Table", "Map", "Process diagram", "Mixed charts"} and all(q["visual"] for q in academic)
    assert len(client.get("/api/writing/questions", params={"task": 1, "ielts_type": "general"}).json()) == 9
    assert len({q["category"] for q in client.get("/api/writing/questions", params={"task": 2}).json()}) == 6
    own = client.post("/api/writing/questions", json={"task": 2, "category": "Direct question", "prompt": "Why do people collect things, and is it a good hobby?"})
    assert own.status_code == 201 and client.delete(f"/api/writing/questions/{own.json()['id']}").status_code == 200
    assert client.post("/api/writing/questions", json={"task": 2, "category": "Line graph", "prompt": "Why do people collect things today?"}).status_code == 422
    assert client.delete(f"/api/writing/questions/{academic[0]['id']}").status_code == 404


# ------------------------------------------------------------- vocabulary
def test_vocabulary_crud_and_review(client):
    summary = client.get("/api/vocabulary/summary").json()
    assert summary["total"] == 153 and summary["statuses"]["new"] == 153
    found = client.get("/api/vocabulary/lookup", params={"term": "strategies"}).json()
    assert found["entry"]["word"] == "strategy" and found["entry"]["ipa"] and found["entry"]["senses"]
    assert client.get("/api/vocabulary/lookup", params={"term": "qqxyz"}).json()["found"] is False
    word = client.post("/api/vocabulary", json={"word": "thorough", "translation_az": "hərtərəfli", "topic": "Study", "source": "reading"})
    assert word.status_code == 201 and word.json()["definition"] and word.json()["ipa"]
    word = word.json()
    assert client.post("/api/vocabulary", json={"word": "Thorough"}).status_code == 409
    assert client.post("/api/vocabulary", json={"word": "123"}).status_code == 422
    edited = {k: word[k] for k in ("word", "ipa", "cefr", "part_of_speech", "definition", "translation_az", "synonyms", "antonyms", "collocations", "examples", "topic", "ielts_focus")} | {"collocations": ["a thorough analysis", " "]}
    assert client.put(f"/api/vocabulary/{word['id']}", json=edited).json()["collocations"] == ["a thorough analysis"]
    first = client.post(f"/api/vocabulary/{word['id']}/review", json={"rating": "good", "mode": "en_az"}).json()
    assert first["word"]["status"] == "learning" and first["word"]["interval_days"] == 1 and first["counts"]["new_today"] == 1
    second = client.post(f"/api/vocabulary/{word['id']}/review", json={"rating": "easy", "mode": "az_en"}).json()
    assert second["word"]["interval_days"] == 7 and second["word"]["status"] == "reviewing"
    for mode in ("en_az", "az_en", "definition", "sentence", "collocation"):
        cards = client.get("/api/vocabulary/practice", params={"mode": mode, "scope": "new", "limit": 20}).json()["cards"]
        assert len(cards) == 20 and all(c["prompt"] and c["answer"] for c in cards)
        cards = [c for c in cards if c["mode"] == mode]
        assert len(cards) >= 10, mode
        if mode == "definition":
            assert all(len(set(c["options"])) == 4 and c["answer"] in c["options"] for c in cards)
        if mode in ("sentence", "collocation"):
            assert all("_____" in c["prompt"] and c["answer"].lower() not in c["prompt"].lower().split() for c in cards)
    daily = client.get("/api/vocabulary/practice").json()["cards"]
    assert len(daily) == 9  # ten new words a day, one is done
    assert client.patch(f"/api/vocabulary/{word['id']}/status", json={"status": "mastered"}).json()["interval_days"] >= 30
    assert client.get("/api/vocabulary", params={"q": "hərtərəfli"}).json()["total"] >= 1
    assert client.get("/api/vocabulary", params={"q": "100%"}).json()["total"] == 0
    client.delete(f"/api/vocabulary/{word['id']}")
    assert client.get("/api/vocabulary/summary").json()["total"] == 153


# ---------------------------------------------------------------- grammar
def test_grammar_flow(client):
    topics = client.get("/api/grammar/topics").json()
    assert len(topics) == 16
    detail = client.get("/api/grammar/topics/articles").json()
    assert detail["rules"] and detail["common_mistakes"] and detail["explanation_az"]
    items = client.get("/api/grammar/topics/articles/exercises", params={"count": 5}).json()
    assert len(items) == 5 and "answers" not in items[0]
    wrong = client.post(f"/api/grammar/exercises/{items[0]['id']}/answer", json={"answer": "definitely wrong"}).json()
    assert wrong["is_correct"] is False and wrong["answers"] and wrong["explanation"]
    assert client.post(f"/api/grammar/exercises/{items[0]['id']}/answer", json={"answer": wrong["answers"][0]}).json()["is_correct"] is True
    assert items[0]["id"] not in [i["id"] for i in client.get("/api/grammar/topics/articles/exercises", params={"count": 5}).json()]
    assert client.get("/api/grammar/history").json()["total"] == 2 and client.get("/api/grammar/history", params={"wrong_only": True}).json()["total"] == 1


def test_every_bundled_exercise_accepts_its_own_answers(client):
    for topic in client.get("/api/grammar/topics").json():
        for item in client.get(f"/api/grammar/topics/{topic['slug']}/exercises", params={"count": 50}).json():
            answers = client.post(f"/api/grammar/exercises/{item['id']}/answer", json={"answer": "?"}).json()["answers"]
            for answer in answers:
                assert client.post(f"/api/grammar/exercises/{item['id']}/answer", json={"answer": answer}).json()["is_correct"], (item, answer)
            if item["exercise_type"] == "correction":
                assert not client.post(f"/api/grammar/exercises/{item['id']}/answer", json={"answer": item["prompt"]}).json()["is_correct"], item


def test_error_database(client):
    body = {"original": "I have went", "corrected": "I have gone", "category": "Perfect tenses", "explanation": "third form"}
    first = client.post("/api/grammar/errors", json=body).json()
    second = client.post("/api/grammar/errors", json=body).json()
    assert second["id"] == first["id"] and second["occurrences"] == 2
    assert len(client.get(f"/api/grammar/errors/{first['id']}/events").json()) == 2
    assert client.post("/api/grammar/errors", json=body | {"category": "Nonsense"}).status_code == 422
    assert client.patch(f"/api/grammar/errors/{first['id']}", json={"resolved": True}).json()["resolved"]
    summary = client.get("/api/grammar/errors/summary").json()
    assert summary["categories"] and summary["trends"][0]["trend"] in ("not enough data", "improving", "worsening", "stable")


# ---------------------------------------------------------------- planner
def test_planner(client, db):
    overview = client.get("/api/planner").json()
    assert set(overview["plan"]["template"]) == set("0123456") and overview["days_left"] == 40
    today = date.fromisoformat(overview["today"])
    window = {"start": today.isoformat(), "end": (today + timedelta(days=13)).isoformat()}
    tasks = client.get("/api/planner/tasks", params=window).json()
    assert len(tasks) >= 14 and len(client.get("/api/planner/tasks", params=window).json()) == len(tasks)  # not generated twice
    own = client.post("/api/planner/tasks", json={"title": "Watch a documentary", "scheduled_date": today.isoformat(), "skill": "listening", "minutes": 25}).json()
    assert client.post("/api/planner/tasks", json={"title": "x", "scheduled_date": today.isoformat(), "link": "https://evil.example"}).status_code == 422
    assert client.patch(f"/api/planner/tasks/{own['id']}", json={"status": "completed"}).json()["completed_at"]
    late = client.post("/api/planner/tasks", json={"title": "Unfinished", "scheduled_date": (today - timedelta(days=2)).isoformat()}).json()
    assert [t["id"] for t in client.get("/api/planner").json()["overdue"]] == [late["id"]]
    assert client.post("/api/planner/reschedule-overdue", json={"strategy": "spread"}).json() == {"moved": 1}
    assert client.get("/api/planner").json()["overdue"] == []
    template = {str(d): [] for d in range(7)}
    template[str(today.weekday())] = [{"title": "Only this", "skill": "reading", "minutes": 45, "link": "/reading"}]
    client.put("/api/planner/plan", json={"name": "New plan", "template": template})
    titles = [t["title"] for t in client.get("/api/planner/tasks", params=window).json()]
    assert titles.count("Only this") == 2 and "Watch a documentary" in titles and "Unfinished" in titles and "Full mock exam" not in titles
    assert client.put("/api/planner/plan", json={"template": {str(d): [] for d in range(7)}}).status_code == 422
    week = client.get("/api/planner/week", params={"start": today.isoformat()}).json()
    assert len(week["days"]) == 7 and week["completed_minutes"] == 25


# ------------------------------------------------- dashboard and analytics
def test_study_time_cannot_be_inflated(client):
    for _ in range(5):
        client.post("/api/study/heartbeat", json={"skill": "speaking", "seconds": 30})
    assert client.get("/api/dashboard").json()["study_minutes_today"] <= 1


def test_dashboard_reports_real_data(client):
    d = client.get("/api/dashboard").json()
    assert d["estimates"]["skills"]["speaking"]["band"] and d["estimates"]["skills"]["listening"]["band"] is None
    assert d["estimates"]["overall"] is None and set(d["estimates"]["missing"]) == {"listening", "reading"}
    assert d["exercises"]["by_skill"]["writing"] == 2 and d["exercises"]["by_skill"]["speaking"] == 2 and d["streak"]["current"] == 1
    assert d["recommendations"] and all(r["reason"] and r["link"].startswith("/") for r in d["recommendations"])
    goals = {g["key"]: g for g in d["checklist"]["goals"]}
    assert goals["new_words"]["done"] == 0 or goals["new_words"]["target"] == 10


@pytest.mark.parametrize("period", ["7", "30", "90", "180", "all"])
def test_analytics_ranges(client, period):
    r = client.get("/api/analytics", params={"range": period})
    assert r.status_code == 200
    data = r.json()
    assert len(data["daily"]) == (1 if period == "all" else int(period))
    assert data["bands"][-1]["speaking"] and data["writing"][-1]["words"] and data["vocabulary"][-1]["saved"] == 153


def test_analytics_custom_range(client):
    assert client.get("/api/analytics", params={"range": "custom"}).status_code == 422
    assert client.get("/api/analytics", params={"range": "custom", "start": "2026-05-02", "end": "2026-05-01"}).status_code == 422
    empty = client.get("/api/analytics", params={"range": "custom", "start": "2020-01-01", "end": "2020-01-10"}).json()
    assert empty["bands"] == [] and len(empty["daily"]) == 10 and sum(d["minutes"] for d in empty["daily"]) == 0


def test_band_history_uses_dates(client, db):
    from sqlalchemy import select

    from app.models import User
    from app.services import performance
    user = db.scalar(select(User).where(User.username == "user-api_core"))
    now = datetime.now(timezone.utc)
    performance.record(db, user.id, "listening", "attempt", 900001, band=6.0, accuracy=0.6, at=now - timedelta(days=20))
    performance.record(db, user.id, "reading", "attempt", 900002, band=6.5, accuracy=0.7, at=now - timedelta(days=10))
    db.commit()
    points = client.get("/api/analytics", params={"range": "30"}).json()["bands"]
    assert [p["overall"] is None for p in points] == [True, True, False]
    assert client.get("/api/dashboard").json()["estimates"]["overall"] == points[-1]["overall"]


# ------------------------------------------------- recycle bin and export
def test_recycle_bin(client):
    answer = client.get("/api/writing/answers").json()["items"][0]
    before = len(client.get("/api/analytics", params={"range": "7"}).json()["writing"])
    client.delete(f"/api/writing/answers/{answer['id']}")
    assert client.get(f"/api/writing/answers/{answer['id']}").status_code == 404
    assert len(client.get("/api/analytics", params={"range": "7"}).json()["writing"]) == before - 1
    kinds = {(i["kind"], i["id"]) for i in client.get("/api/data/recycle-bin").json()}
    assert ("writing_answer", answer["id"]) in kinds and any(k == "word" for k, _ in kinds)
    assert client.post(f"/api/data/recycle-bin/writing_answer/{answer['id']}/restore").status_code == 200
    assert client.get(f"/api/writing/answers/{answer['id']}").status_code == 200
    assert len(client.get("/api/analytics", params={"range": "7"}).json()["writing"]) == before
    assert client.delete(f"/api/data/recycle-bin/writing_answer/{answer['id']}").status_code == 409  # not in the bin
    word = next(i for i in client.get("/api/data/recycle-bin").json() if i["kind"] == "word")
    assert client.delete(f"/api/data/recycle-bin/word/{word['id']}").status_code == 200
    assert not any(i["kind"] == "word" for i in client.get("/api/data/recycle-bin").json())


def test_deleting_a_recording_for_good_removes_the_file(client):
    from app.config import RECORDINGS_DIR
    count = len(list(RECORDINGS_DIR.iterdir()))
    rec = client.get("/api/speaking/recordings").json()[0]
    client.delete(f"/api/speaking/recordings/{rec['id']}")
    assert len(list(RECORDINGS_DIR.iterdir())) == count
    client.delete(f"/api/data/recycle-bin/recording/{rec['id']}")
    assert len(list(RECORDINGS_DIR.iterdir())) == count - 1


def test_export_contains_everything_except_secrets(client):
    client.patch("/api/settings", json={"ai_provider": "anthropic", "ai_api_key": "top-secret-export-key"})
    data = client.get("/api/data/export")
    content = data.json()
    assert "encrypted" not in data.text and "argon2" not in data.text and content["writing_answers"] and content["vocabulary"] and content["ai_assessments"][0]["model"] == "local-rules"
    client.patch("/api/settings", json={"ai_provider": "none", "ai_api_key": ""})
    assert client.get("/api/assessments").json()["items"][0]["assessment_version"] == "local-1.0"


def test_reply_only_after_commit(client, monkeypatch):
    """A failed commit must never be answered with success."""
    from sqlalchemy.orm import Session

    def broken(self):
        raise RuntimeError("disk full")

    monkeypatch.setattr(Session, "commit", broken)
    failed = None
    try:
        failed = client.patch("/api/settings", json={"daily_study_minutes": 77}).status_code
    except RuntimeError:
        failed = 500
    monkeypatch.undo()
    assert failed == 500
    assert client.get("/api/settings").json()["daily_study_minutes"] != 77


def test_committed_when_the_reply_starts(client, db):
    from sqlalchemy import event
    from app.database import SessionLocal

    order = []
    listener = lambda session: order.append("commit")  # noqa: E731
    event.listen(SessionLocal, "after_commit", listener)
    app = client.app
    original = app.middleware_stack

    async def watched(scope, receive, send):
        async def note(message):
            if message["type"] == "http.response.start":
                order.append("reply")
            await send(message)
        await original(scope, receive, note)

    app.middleware_stack = watched
    try:
        client.patch("/api/settings", json={"daily_study_minutes": 80})
    finally:
        app.middleware_stack = original
        event.remove(SessionLocal, "after_commit", listener)
    assert order[-1] == "reply" and "commit" in order
