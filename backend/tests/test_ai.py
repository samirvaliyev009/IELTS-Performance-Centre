"""The AI layer against a local stand-in server that speaks the Claude streaming format and the OpenAI chat format.
No real provider is contacted."""
import json
import struct
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

STATE: dict = {"mode": "ok", "requests": []}
BAD_BAND = {"band": 6.74, "reason": "r", "evidence": ["more people travel by train", "a sentence that is not in the answer"], "improve": "i"}


def example(schema: dict):
    """The smallest value that satisfies a JSON schema."""
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object":
        if "evidence" in schema["properties"]:
            return BAD_BAND
        return {k: example(v)[:4] if k == "options" else example(v) for k, v in schema["properties"].items()}
    if kind == "array":
        return [example(schema["items"]) for _ in range(5)]
    return {"string": "sample text {} ___", "number": 5, "integer": 5, "boolean": True}[kind]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["content-length"]))
        body = json.loads(raw) if self.headers["content-type"] == "application/json" else {"raw": raw}
        STATE["requests"].append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
        mode = STATE["mode"]
        if mode == "denied":
            return self.reply(401, {"type": "error", "error": {"type": "authentication_error", "message": "bad key"}})
        if self.path.startswith("/v1/messages"):
            if mode == "no-fallback" and "fallbacks" in body:
                return self.reply(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "fallbacks: not supported"}})
            text = json.dumps(example(body["output_config"]["format"]["schema"]))
            if mode == "broken":
                text = '{"lexical'
            stop = {"refusal": "refusal", "long": "max_tokens"}.get(mode, "end_turn")
            events = [("message_start", {"message": {"id": "m", "type": "message", "role": "assistant", "content": [], "model": body["model"], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}}),
                      ("content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}), ("content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": text}}),
                      ("content_block_stop", {"index": 0}), ("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 5}}), ("message_stop", {})]
            return self.reply(200, "".join(f"event: {n}\ndata: {json.dumps({'type': n, **d})}\n\n" for n, d in events).encode(), "text/event-stream")
        if self.path == "/v1/audio/transcriptions":
            return self.reply(200, {"text": "um I think that travelling by train is comfortable"})
        if mode == "plain-only" and "response_format" in body:
            return self.reply(400, {"error": {"message": "response_format is not supported"}})
        schema = json.loads(body["messages"][0]["content"].split("schema:\n", 1)[1].split("\nWrite every")[0])
        return self.reply(200, {"choices": [{"finish_reason": "stop", "message": {"content": "```json\n" + json.dumps(example(schema)) + "\n```"}}]})


@pytest.fixture(scope="module")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


@pytest.fixture
def claude(client, server):
    STATE.update(mode="ok", requests=[])
    client.patch("/api/settings", json={"ai_provider": "anthropic", "ai_base_url": server, "ai_model": "claude-opus-5-6", "ai_api_key": "test-key-abcdefgh"})
    return client


@pytest.fixture
def compatible(client, server):
    STATE.update(mode="ok", requests=[])
    client.patch("/api/settings", json={"ai_provider": "openai", "ai_base_url": f"{server}/v1", "ai_model": "local-model", "ai_api_key": "other-key-12345678"})
    return client


def essay(client, text="In my view, more people travel by train because it is comfortable and cheap, and this helps the environment in many cities."):
    question = client.get("/api/writing/questions", params={"task": 2}).json()[0]
    a = client.post("/api/writing/answers", json={"question_id": question["id"], "fresh": True}).json()
    client.patch(f"/api/writing/answers/{a['id']}", json={"text": text, "time_spent_seconds": 5, "revision": 0})
    return a["id"]


def test_claude_request_and_result(claude):
    done = claude.post(f"/api/writing/answers/{essay(claude)}/submit", json={"method": "ai"}).json()["assessment"]
    sent = STATE["requests"][-1]
    assert "test-key-abcdefgh" in (sent["headers"].get("x-api-key") or sent["headers"]["authorization"]) and sent["body"]["stream"] is True
    assert sent["body"]["output_config"]["format"]["type"] == "json_schema" and sent["body"]["output_config"]["effort"] == "medium"
    assert not {"temperature", "top_p", "thinking", "tool_choice"} & set(sent["body"]) and sent["body"]["fallbacks"] == "default"
    assert "<answer>" in sent["body"]["messages"][0]["content"]
    assert done["method"] == "ai" and done["details"]["model"] == "claude-opus-5-6" and done["details"]["version"] == "examiner-1.0"
    assert done["task_achievement"] == 6.5  # 6.74 is rounded to a valid half band
    assert done["details"]["criteria"]["task_achievement"]["evidence"] == ["more people travel by train"]  # invented quotations are removed
    audit = claude.get("/api/assessments", params={"skill": "writing"}).json()["items"][0]
    assert audit["provider"] == "anthropic" and audit["original_answer"] and audit["criterion_scores"]["lexical_resource"] == 6.5


def test_fallback_option_is_dropped_when_unsupported(claude):
    STATE["mode"] = "no-fallback"
    assert claude.post("/api/settings/test-ai").json() == {"ok": True, "model": "claude-opus-5-6"}
    assert ["fallbacks" in r["body"] for r in STATE["requests"]] == [True, False]


@pytest.mark.parametrize("mode, words", [("denied", "rejected the API key"), ("refusal", "declined"), ("long", "too long"), ("broken", "incomplete")])
def test_failures_are_explained_and_nothing_is_lost(claude, mode, words):
    STATE["mode"] = mode
    answer = essay(claude)
    failed = claude.post(f"/api/writing/answers/{answer}/submit", json={"method": "ai"})
    assert failed.status_code == 502 and words in failed.json()["detail"] and "test-key" not in failed.text
    assert claude.get(f"/api/writing/answers/{answer}").json()["text"].startswith("In my view")
    automatic = claude.post(f"/api/writing/answers/{answer}/submit", json={"method": "auto"}).json()["assessment"]
    assert automatic["method"] == "local" and words in automatic["details"]["notice"]


def test_speaking_never_scores_pronunciation_from_text(claude):
    question = claude.get("/api/speaking/questions", params={"part": 1}).json()[0]
    a = claude.post("/api/speaking/answers", json={"question_id": question["id"], "transcript": "Well, more people travel by train these days, I suppose."}).json()
    result = claude.post(f"/api/speaking/answers/{a['id']}/assess", json={"method": "ai"}).json()["assessment"]
    assert result["method"] == "ai" and result["pronunciation"] is None and result["fluency_coherence"] is None and result["lexical_resource"] == 6.5
    schema = STATE["requests"][-1]["body"]["output_config"]["format"]["schema"]
    assert "fluency_coherence" not in schema["properties"] and "pronunciation" not in schema["properties"]


def test_generators(claude):
    card = claude.post("/api/speaking/generate", json={"part": 2, "topic": "museums"})
    assert card.status_code == 201 and [q["part"] for q in card.json()] == [2] + [3] * 5
    assert len(claude.post("/api/speaking/generate", json={"part": 1}).json()) == 5
    assert claude.post("/api/writing/generate", json={"task": 2, "category": "Opinion essay"}).status_code == 201
    chart = claude.post("/api/writing/generate", json={"task": 1, "category": "Line graph"}).json()
    assert chart["visual"]["series"] and len(chart["visual"]["data"]) == 5
    assert claude.post("/api/writing/generate", json={"task": 1, "category": "Map"}).status_code == 422
    passage = claude.post("/api/reading/generate", json={"ielts_type": "academic"}).json()  # gap answers that are not in the text are dropped
    attempt = claude.post("/api/attempts", json={"skill": "reading", "test_id": passage["id"]}).json()
    assert {q["type"] for q in attempt["questions"]} == {"true_false_not_given"} or len(attempt["questions"]) >= 8
    exercises = claude.post("/api/grammar/topics/articles/generate", json={"count": 5})
    assert exercises.status_code == 201 or exercises.json()["code"] == "ai_error"
    assert claude.post("/api/vocabulary/enrich", json={"word": "vital"}).json()["cefr"] == "A1"


def test_compatible_provider_with_and_without_structured_output(compatible):
    for mode, expected in (("ok", 1), ("plain-only", 3)):
        STATE.update(mode=mode, requests=[])
        done = compatible.post(f"/api/writing/answers/{essay(compatible)}/submit", json={"method": "ai"})
        assert done.status_code == 200 and done.json()["assessment"]["details"]["model"] == "local-model" and len(STATE["requests"]) == expected
    assert STATE["requests"][0]["headers"]["authorization"] == "Bearer other-key-12345678"


def test_explanations_in_azerbaijani_are_requested(compatible):
    compatible.patch("/api/settings", json={"explanation_language": "az"})
    compatible.post(f"/api/writing/answers/{essay(compatible)}/submit", json={"method": "ai"})
    assert "in Azerbaijani" in STATE["requests"][-1]["body"]["messages"][0]["content"]
    compatible.patch("/api/settings", json={"explanation_language": "en"})


def test_speech_service(client, server):
    STATE.update(mode="ok", requests=[])
    client.patch("/api/settings", json={"transcription_provider": "openai", "transcription_base_url": f"{server}/v1", "transcription_model": "stt", "transcription_api_key": "speech-key-12345", "pronunciation_model": "audio-model", "ai_provider": "none"})
    question = client.get("/api/speaking/questions", params={"part": 1}).json()[1]
    a = client.post("/api/speaking/answers", json={"question_id": question["id"], "input_mode": "recorded"}).json()
    rec = client.post("/api/speaking/recordings", json={"answer_id": a["id"], "mime_type": "audio/webm"}).json()
    client.post(f"/api/speaking/recordings/{rec['id']}/finish", data={"duration": 5, "metrics": '{"silence_ratio": 0.2, "long_pause_count": 0}'}, files={"file": ("a", b"1" * 100, "audio/webm")})
    assert "train" in client.post(f"/api/speaking/recordings/{rec['id']}/transcribe").json()["transcript"]
    assert STATE["requests"][-1]["headers"]["authorization"] == "Bearer speech-key-12345"
    client.post(f"/api/speaking/answers/{a['id']}/assess", json={})
    wav = b"RIFF" + struct.pack("<I", 36) + b"WAVE" + b"0" * 40
    result = client.post(f"/api/speaking/answers/{a['id']}/pronunciation", files={"wav": ("a.wav", wav)}).json()["assessment"]
    assert result["pronunciation"] == 5 and result["details"]["pronunciation_audio"]["source"] == "audio"
    assert STATE["requests"][-1]["body"]["messages"][1]["content"][1]["type"] == "input_audio"
    assert client.post(f"/api/speaking/answers/{a['id']}/pronunciation", files={"wav": ("a.wav", b"nope")}).status_code == 422


def test_offline_transcription_gets_no_prompt(monkeypatch, tmp_path):
    """A prompt with hesitations made Whisper leave out most of an answer."""
    import types
    from app.services import transcription
    calls = []
    monkeypatch.setattr(transcription, "whisper_installed", lambda: True)
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=lambda *a, **k: types.SimpleNamespace(
        transcribe=lambda path, **options: (calls.append(options) or iter([types.SimpleNamespace(text=" One."), types.SimpleNamespace(text=" Two.")]), None))))
    monkeypatch.setattr(transcription, "_models", {})
    assert transcription._whisper(tmp_path / "a.webm", "small.en") == "One. Two."
    assert calls and not {"initial_prompt", "hotwords"} & set(calls[0])
