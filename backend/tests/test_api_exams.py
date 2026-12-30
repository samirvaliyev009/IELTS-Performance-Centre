"""Listening, reading, mock examinations, backup and restore."""
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

LEAKS = ("explanation", "answers", "is_correct", "transcript")


def solution(db, skill, test_id, wrong=0, section=None):
    from app.models import ListeningQuestion, ReadingQuestion
    model = ListeningQuestion if skill == "listening" else ReadingQuestion
    rows = db.scalars(select(model).where(model.test_id == test_id).order_by(model.number)).all()
    if section:
        rows = [r for r in rows if r.section == section]
    return {str(r.number): ("zzz" if i < wrong else r.answers[0]) for i, r in enumerate(rows)}


@pytest.mark.parametrize("skill, wrong, band", [("listening", 8, 7.5), ("reading", 0, 9.0)])
def test_exam_attempt(client, db, skill, wrong, band):
    test = client.get(f"/api/{skill}/tests").json()[0]
    assert sum(s["questions"] for s in test["sections"]) == 40
    attempt = client.post("/api/attempts", json={"skill": skill, "test_id": test["id"], "mode": "exam"}).json()
    assert attempt["deadline"] and not any(f'"{leak}"' in json.dumps(attempt) for leak in LEAKS)
    draft = solution(db, skill, test["id"], wrong)
    assert client.patch(f"/api/attempts/{attempt['id']}", json={"draft": draft, "flags": [3, 9]}).status_code == 200
    again = client.get(f"/api/attempts/{attempt['id']}").json()  # as after closing the browser
    assert again["draft"] == draft and again["flags"] == [3, 9]
    result = client.post(f"/api/attempts/{attempt['id']}/submit", json={"draft": draft}).json()
    assert result["raw_score"] == 40 - wrong and result["band"] == band and result["total"] == 40
    assert all(q["explanation"] and q["answers"] for q in result["questions"]) and sum(s["correct"] for s in result["by_section"]) == 40 - wrong
    if skill == "listening":
        assert all(s["transcript"] for s in result["sections"])
    assert client.patch(f"/api/attempts/{attempt['id']}", json={"draft": {}}).status_code == 409
    assert client.post(f"/api/attempts/{attempt['id']}/submit", json={"draft": {}}).json()["raw_score"] == 40 - wrong
    assert client.get(f"/api/{skill}/tests").json()[0]["best_band"] == band


def test_section_practice_gives_accuracy_but_no_band(client, db):
    test = client.get("/api/reading/tests", params={"ielts_type": "general"}).json()[0]
    attempt = client.post("/api/attempts", json={"skill": "reading", "test_id": test["id"], "section": 2}).json()
    assert attempt["deadline"] is None and {q["section"] for q in attempt["questions"]} == {2} and len(attempt["sections"]) == 1
    result = client.post(f"/api/attempts/{attempt['id']}/submit", json={"draft": solution(db, "reading", test["id"], 1, 2)}).json()
    assert result["band"] is None and result["raw_score"] == result["total"] - 1
    assert client.get("/api/question-types/reading").json()
    assert client.post("/api/attempts", json={"skill": "reading", "test_id": test["id"], "section": 4}).status_code == 422


def test_time_limit_is_enforced_by_the_server(client, db):
    from app.models import TestAttempt, utcnow
    test = client.get("/api/reading/tests").json()[1]
    attempt = client.post("/api/attempts", json={"skill": "reading", "test_id": test["id"], "mode": "exam"}).json()
    draft = solution(db, "reading", test["id"], 30)
    client.patch(f"/api/attempts/{attempt['id']}", json={"draft": draft})
    db.get(TestAttempt, attempt["id"]).deadline = utcnow() - timedelta(minutes=5)
    db.commit()
    late = solution(db, "reading", test["id"], 0)
    assert client.patch(f"/api/attempts/{attempt['id']}", json={"draft": late}).status_code == 409
    result = client.get(f"/api/attempts/{attempt['id']}").json()
    assert result["status"] == "completed" and result["auto_submitted"] and result["raw_score"] == 10


def test_all_answer_keys_score_full_marks(client, db):
    for skill, params in (("listening", {}), ("reading", {"ielts_type": "academic"}), ("reading", {"ielts_type": "general"})):
        for test in client.get(f"/api/{skill}/tests", params=params).json():
            attempt = client.post("/api/attempts", json={"skill": skill, "test_id": test["id"]}).json()
            assert client.post(f"/api/attempts/{attempt['id']}/submit", json={"draft": solution(db, skill, test["id"])}).json()["raw_score"] == 40


def test_listening_audio(client):
    test = client.get("/api/listening/tests").json()[0]
    attempt = client.post("/api/attempts", json={"skill": "listening", "test_id": test["id"], "section": 1}).json()
    url = f"/api/listening/audio/{attempt['sections'][0]['audio']}"
    part = client.get(url, headers={"Range": "bytes=0-1023"})
    assert part.status_code == 206 and part.headers["content-type"] == "audio/mpeg"
    assert client.get("/api/listening/audio/..%2F..%2Fseed.py").status_code == 404


def test_highlights(client):
    test = client.get("/api/reading/tests").json()[0]
    body = {"reading_test_id": test["id"], "section": 1, "paragraph": 0, "start": 0, "end": 25}
    saved = client.post("/api/highlights", json=body)
    assert saved.status_code == 201 and len(saved.json()["text"]) == 25
    assert client.post("/api/highlights", json=body | {"end": 999999}).status_code == 422
    client.patch(f"/api/highlights/{saved.json()['id']}", json={"note": "useful"})
    assert client.get("/api/highlights", params={"reading_test_id": test["id"]}).json()[0]["note"] == "useful"
    assert client.delete(f"/api/highlights/{saved.json()['id']}").status_code == 200


# ------------------------------------------------------------------ mocks
def test_full_mock_exam(client, db):
    mock = client.post("/api/mocks", json={"kind": "academic"}).json()
    assert [s["skill"] for s in mock["stages"]] == ["listening", "reading", "writing", "speaking"] and mock["material"] is None
    url = f"/api/mocks/{mock['id']}"
    for skill, wrong in (("listening", 10), ("reading", 10)):
        state = client.post(f"{url}/start").json()
        assert state["material"]["skill"] == skill and not any(f'"{leak}"' in json.dumps(state) for leak in LEAKS)
        attempt = state["material"]["id"]
        client.patch(f"/api/attempts/{attempt}", json={"draft": solution(db, skill, state["material"]["test"]["id"], wrong)})
        state = client.post(f"{url}/complete", json={}).json()
    assert state["bands"] == {"listening": 7.0, "reading": 7.0} and state["stage_index"] == 2

    state = client.post(f"{url}/start").json()
    assert state["stages"][2]["deadline"] and [m["question"]["task"] for m in state["material"]] == [1, 2]
    from app.content.writing_task2_a import ESSAYS_A
    for item, text in zip(state["material"], ("The chart shows changes. " * 12, ESSAYS_A[0]["model"])):
        client.patch(f"/api/writing/answers/{item['id']}", json={"text": text, "time_spent_seconds": 100, "revision": 0})
    state = client.post(f"{url}/complete", json={}).json()
    tasks = next(r for r in state["report"]["results"] if r["skill"] == "writing")["details"]["tasks"]
    assert tasks[0]["band"] < tasks[1]["band"] and state["bands"]["writing"]
    assert client.patch(f"/api/writing/answers/{state['stages'][2]['answer_ids'][0]}", json={"text": "late", "time_spent_seconds": 1, "revision": 9}).status_code == 409

    state = client.post(f"{url}/start").json()
    assert [m["question"]["part"] for m in state["material"]] == [1] * 8 + [2] + [3] * 5
    for item in state["material"]:
        model = client.get(f"/api/speaking/questions/{item['question']['id']}/model").json()["model_answer"]
        client.patch(f"/api/speaking/answers/{item['id']}", json={"transcript": model})
    state = client.post(f"{url}/complete", json={}).json()
    assert state["status"] == "completed" and state["overall"] and state["report"]["recommendations"] and "not official" in state["report"]["disclaimer"]
    assert client.get("/api/mocks").json()[0]["overall"] == state["overall"]
    assert client.get("/api/dashboard").json()["estimates"]["overall"]
    client.delete(url)
    assert client.get(url).status_code == 404
    assert client.post(f"/api/data/recycle-bin/mock/{mock['id']}/restore").status_code == 200
    assert client.get(url).json()["overall"] == state["overall"]


def test_mock_kinds_and_abandon(client):
    assert client.post("/api/mocks", json={"kind": "custom"}).status_code == 422
    custom = client.post("/api/mocks", json={"kind": "custom", "ielts_type": "general", "skills": ["speaking", "listening"]}).json()
    assert [s["skill"] for s in custom["stages"]] == ["listening", "speaking"]
    assert client.post(f"/api/mocks/{custom['id']}/abandon").json()["status"] == "abandoned"
    general = client.post("/api/mocks", json={"kind": "general"}).json()
    from_reading = client.get("/api/reading/tests", params={"ielts_type": "general"}).json()
    assert general["stages"][1]["test_id"] in [t["id"] for t in from_reading]


def test_expired_mock_writing_is_closed_with_the_saved_text(client, db):
    from sqlalchemy.orm.attributes import flag_modified

    from app.models import MockExamination, utcnow
    mock = client.post("/api/mocks", json={"kind": "writing"}).json()
    state = client.post(f"/api/mocks/{mock['id']}/start").json()
    client.patch(f"/api/writing/answers/{state['material'][1]['id']}", json={"text": "Cities need trees because they cool the streets. " * 8, "time_spent_seconds": 5, "revision": 0})
    row = db.get(MockExamination, mock["id"])
    row.config["stages"][0]["deadline"] = (utcnow() - timedelta(minutes=2)).isoformat()
    flag_modified(row, "config")
    db.commit()
    state = client.get(f"/api/mocks/{mock['id']}").json()
    assert state["status"] == "completed" and state["report"]["results"][0]["details"]["tasks"][0]["band"] == 0
    assert state["bands"]["writing"] is not None and state["overall"] is None


# ---------------------------------------------------------------- backups
def test_backup_and_restore(client, db):
    word = client.post("/api/vocabulary", json={"word": "keepsake", "definition": "x"}).json()
    question = client.get("/api/speaking/questions", params={"part": 2}).json()[0]
    answer = client.post("/api/speaking/answers", json={"question_id": question["id"], "input_mode": "recorded"}).json()
    rec = client.post("/api/speaking/recordings", json={"answer_id": answer["id"], "mime_type": "audio/webm"}).json()
    client.post(f"/api/speaking/recordings/{rec['id']}/finish", data={"duration": 3}, files={"file": ("a", b"sound" * 50, "audio/webm")})
    made = client.post("/api/data/backups")
    assert made.status_code == 201 and made.json()["recordings"] >= 1
    name = made.json()["name"]
    # change and destroy data after the backup
    client.delete(f"/api/vocabulary/{word['id']}")
    client.delete(f"/api/data/recycle-bin/word/{word['id']}")
    client.delete(f"/api/speaking/recordings/{rec['id']}")
    client.delete(f"/api/data/recycle-bin/recording/{rec['id']}")
    client.post("/api/vocabulary", json={"word": "afterwards-only", "definition": "x"})
    db.close()
    assert client.post(f"/api/data/backups/{name}/restore", json={"confirm": "yes"}).status_code == 422
    done = client.post(f"/api/data/backups/{name}/restore", json={"confirm": "RESTORE"})
    assert done.status_code == 200 and "before-restore" in done.json()["safety_backup"]
    assert client.get("/api/vocabulary", params={"q": "keepsake"}).json()["total"] == 1
    assert client.get("/api/vocabulary", params={"q": "afterwards"}).json()["total"] == 0
    assert client.get(f"/api/speaking/recordings/{rec['id']}/audio").content == b"sound" * 50
    client.post(f"/api/data/backups/{done.json()['safety_backup']}/restore", json={"confirm": "RESTORE"})  # undo
    assert client.get("/api/vocabulary", params={"q": "afterwards"}).json()["total"] == 1


def test_bad_backup_files_change_nothing(client):
    total = client.get("/api/vocabulary").json()["total"]
    assert client.post("/api/data/backups/upload", files={"file": ("x.zip", b"not a zip")}).status_code == 400
    assert client.get("/api/data/backups/..%2F..%2Fsecret.key").status_code in (400, 404)
    import io
    import zipfile

    from app.config import APP_NAME, VERSION
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("manifest.json", json.dumps({"application": APP_NAME, "version": VERSION, "created_at": "2026-01-01T00:00:00+00:00"}))
        z.writestr("database.dump", b"garbage")
    uploaded = client.post("/api/data/backups/upload", files={"file": ("x.zip", data.getvalue())}).json()
    assert client.post(f"/api/data/backups/{uploaded['name']}/restore", json={"confirm": "RESTORE"}).status_code == 400
    assert client.get("/api/vocabulary").json()["total"] == total and client.get("/api/health").json()["status"] == "ok"
    names = [b["name"] for b in client.get("/api/data/backups").json()["items"]]
    assert client.delete(f"/api/data/backups/{names[0]}").status_code == 200


def test_interrupted_recording_survives_a_restart(client):
    from app import maintenance
    from app.config import RECORDINGS_DIR
    from app.database import session_scope
    from app.models import SpeakingRecording, utcnow
    question = client.get("/api/speaking/questions", params={"part": 2}).json()[1]
    answer = client.post("/api/speaking/answers", json={"question_id": question["id"], "input_mode": "recorded"}).json()
    kept = client.post("/api/speaking/recordings", json={"answer_id": answer["id"], "mime_type": "audio/webm"}).json()
    client.put(f"/api/speaking/recordings/{kept['id']}/chunk", params={"offset": 0, "seconds": 5}, content=b"q" * 700)
    maintenance.recover()  # clears what other tests left behind
    empty = client.post("/api/speaking/recordings", json={"answer_id": answer["id"], "mime_type": "audio/webm"}).json()
    files = len(list(RECORDINGS_DIR.iterdir()))
    maintenance.recover()
    assert len(list(RECORDINGS_DIR.iterdir())) == files  # a browser may still send the first piece after a restart
    assert client.put(f"/api/speaking/recordings/{empty['id']}/chunk", params={"offset": 0, "seconds": 0}, content=b"").status_code == 200
    with session_scope() as db:
        db.get(SpeakingRecording, empty["id"]).created_at = utcnow() - timedelta(days=2)
    maintenance.recover()
    ids = [r["id"] for r in client.get("/api/speaking/recordings/recoverable").json()]
    assert kept["id"] in ids and empty["id"] not in ids and len(list(RECORDINGS_DIR.iterdir())) == files - 1
    saved = client.post(f"/api/speaking/recordings/{kept['id']}/finish", data={"duration": 0}).json()
    assert saved["status"] == "saved" and saved["duration_seconds"] == 5 and saved["size_bytes"] == 700
