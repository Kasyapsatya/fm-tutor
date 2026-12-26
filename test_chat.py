"""The chat page's server, with a local stand-in for the model. No key needed."""
import json
import os
import re
import sqlite3
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from chat import make_app  # noqa: E402

os.environ["NO_PROXY"] = "127.0.0.1,localhost"


class StandIn:
    """Calls one tool for each new question, then replies. Keeps every request it was sent."""

    def __init__(self):
        self.seen, self.fail, self.gate = [], False, threading.Event()
        self.gate.set()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.seen.append(body)
                outer.gate.wait(10)
                self.send_response(400 if outer.fail else 200)
                stream = body.get("stream") and not outer.fail
                self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
                self.end_headers()
                if outer.fail:
                    self.wfile.write(b'{"error": {"message": "quota used up"}}')
                    return
                last = body["messages"][-1]
                offered = [t["function"]["name"] for t in body.get("tools", [])]
                if "delegate_task_to_member" in offered:  # the lead: always chooses Annuities
                    deltas = [{"tool_calls": [{"index": 0, "id": f"d{len(outer.seen)}", "type": "function", "function": {
                        "name": "delegate_task_to_member",
                        "arguments": json.dumps({"member_id": "annuities", "task": "in the lead's words"})}}]}]
                elif last["role"] == "tool":
                    text = "\n".join(m["content"] for m in body["messages"] if m["role"] == "user")
                    history = re.findall(r"^input: (.*)$", text, re.M)
                    asked = history + [text.split("</team_history_context>")[-1].strip()]
                    deltas = [{"content": "You asked: "}, {"content": " / ".join(asked)}]
                else:
                    deltas = [{"tool_calls": [{"index": 0, "id": f"c{len(outer.seen)}", "type": "function", "function": {
                        "name": "level_annuity", "arguments": json.dumps(dict(
                            payment=1000, number_of_payments=10, rate=0.05, deferred_years=5))}}]}]
                if not stream:
                    message = {"role": "assistant", "content": "".join(d.get("content", "") for d in deltas) or None}
                    if "tool_calls" in deltas[0]:
                        message["tool_calls"] = deltas[0]["tool_calls"]
                    self.wfile.write(json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": [
                        {"index": 0, "message": message, "finish_reason": "stop"}]}).encode())
                    return
                for delta in deltas + [{}]:
                    end = None if delta else ("stop" if "content" in deltas[0] else "tool_calls")
                    chunk = {"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "m",
                             "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                self.wfile.write(b"data: [DONE]\n\n")

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def model(self):
        from agno.models.openai.like import OpenAILike
        return OpenAILike(id="m", api_key="none", base_url=f"http://127.0.0.1:{self.server.server_port}/v1")


@pytest.fixture
def stand_in():
    s = StandIn()
    yield s
    s.server.shutdown()


def client(path, stand_in):
    return TestClient(make_app(path, stand_in.model), base_url="http://127.0.0.1")


def ask(page, chat, text):
    r = page.post(f"/api/chats/{chat}/ask", json={"text": text})
    assert r.status_code == 200, r.text
    return [json.loads(line) for line in r.text.splitlines()]


def test_streams_and_logs_the_tools(tmp_path, stand_in):
    events = ask(client(tmp_path / "c.db", stand_in), uuid.uuid4(), "first question")
    assert [e["type"] for e in events] == ["agent", "tool_start", "tool", "text", "text", "done"]
    turn = events[-1]["turn"]
    assert turn["reply"] == "You asked: first question" and turn["status"] == "Last check passed."
    assert turn["calls"][0]["tool"] == "level_annuity" and turn["agent"] == "Annuities"


def test_remembers_within_a_chat_but_not_across_chats_and_survives_a_restart(tmp_path, stand_in):
    one, two = str(uuid.uuid4()), str(uuid.uuid4())
    page = client(tmp_path / "c.db", stand_in)
    ask(page, one, "first question")
    assert ask(page, one, "second question")[-1]["turn"]["reply"] == "You asked: first question / second question"
    assert ask(page, two, "other question")[-1]["turn"]["reply"] == "You asked: other question"

    page = client(tmp_path / "c.db", stand_in)  # as if the app was closed and started again
    assert [c["id"] for c in page.get("/api/chats").json()] == [two, one]
    saved = page.get(f"/api/chats/{one}").json()
    assert saved["title"] == "first question"
    assert [t["question"] for t in saved["turns"]] == ["first question", "second question"]
    assert saved["turns"][0]["calls"]
    assert "first question / second question / third" in ask(page, one, "third")[-1]["turn"]["reply"]


def test_remembers_a_long_chat(tmp_path, stand_in):
    page, chat = client(tmp_path / "c.db", stand_in), uuid.uuid4()
    for k in range(6):
        events = ask(page, chat, f"q{k}")
    assert events[-1]["turn"]["reply"] == "You asked: q0 / q1 / q2 / q3 / q4 / q5"


def test_failed_reply_is_kept_and_can_be_tried_again(tmp_path, stand_in):
    page, chat = client(tmp_path / "c.db", stand_in), uuid.uuid4()
    stand_in.fail = True
    turn = ask(page, chat, "question")[-1]["turn"]
    assert turn["state"] == "error" and "quota used up" in turn["reply"]
    stand_in.fail = False
    assert ask(page, chat, "question")[-1]["turn"]["reply"].endswith("question")
    assert [t["state"] for t in page.get(f"/api/chats/{chat}").json()["turns"]] == ["done"]


def test_one_question_at_a_time(tmp_path, stand_in):
    page, chat = client(tmp_path / "c.db", stand_in), uuid.uuid4()
    stand_in.gate.clear()
    first = threading.Thread(target=ask, args=(page, chat, "slow"))
    first.start()
    while not stand_in.seen:
        pass
    other = client(tmp_path / "c2.db", stand_in)
    assert other.get("/api/chats").json() == []
    assert page.post(f"/api/chats/{chat}/ask", json={"text": "again"}).status_code == 409
    assert page.delete(f"/api/chats/{chat}").status_code == 409
    stand_in.gate.set()
    first.join()


def test_rename_and_delete(tmp_path, stand_in):
    page, chat = client(tmp_path / "c.db", stand_in), uuid.uuid4()
    ask(page, chat, "question")
    page.patch(f"/api/chats/{chat}", json={"title": "Annuities"})
    assert page.get("/api/chats").json()[0]["title"] == "Annuities"
    assert page.delete(f"/api/chats/{chat}").status_code == 200
    assert page.get("/api/chats").json() == [] and page.get(f"/api/chats/{chat}").status_code == 404
    assert ask(page, chat, "new")[-1]["turn"]["reply"] == "You asked: new"  # the tutor forgot it too


def test_only_this_computer(tmp_path, stand_in):
    page = client(tmp_path / "c.db", stand_in)
    assert page.get("/api/chats", headers={"Host": "elsewhere.example"}).status_code == 400
    assert page.get("/").status_code == 200


def test_visitors_bring_a_key_and_see_only_their_own_chats(tmp_path, stand_in):
    app = make_app(tmp_path / "c.db", stand_in.model, own_keys=True)
    nobody, ann, ben = [TestClient(app, base_url="https://demo.example", headers=h) for h in (
        {}, {"X-Google-Key": "a" * 39}, {"X-Google-Key": "b" * 39})]
    chat = str(uuid.uuid4())
    assert ask(ann, chat, "ann's question")[-1]["turn"]["state"] == "done"
    path, title, question = f"/api/chats/{chat}", {"title": "changed"}, {"text": "hello"}

    assert nobody.get("/").status_code == nobody.get("/api/about").status_code == 200
    for r in (nobody.get("/api/chats"), nobody.get(path), nobody.post(path + "/ask", json=question),
              nobody.patch(path, json=title), nobody.delete(path)):
        assert r.status_code == 401
    assert ben.get("/api/chats").json() == []
    assert ben.get(path).status_code == ben.post(path + "/ask", json=question).status_code == 404
    ben.patch(path, json=title)
    ben.delete(path)
    assert [c["title"] for c in ann.get("/api/chats").json()] == ["ann's question"]
    assert len(ann.get(path).json()["turns"]) == 1
    ann.delete(path)
    assert ann.get("/api/chats").json() == []


def test_the_visitors_key_reaches_every_model_and_is_not_stored(tmp_path, stand_in, monkeypatch):
    used, key = [], "visitor-key-" + "k" * 27
    monkeypatch.setenv("GOOGLE_API_KEY", "the-server's-own-key")

    def model(setting="FM_MODEL", api_key=None):
        used.append((setting, api_key))
        return stand_in.model()
    monkeypatch.setattr("chat.default_model", model)
    monkeypatch.setattr("team.default_model", lambda *a: pytest.fail("the server's key would be used"))
    page = TestClient(make_app(tmp_path / "c.db", own_keys=True), headers={"X-Google-Key": key})
    assert ask(page, uuid.uuid4(), "a question")[-1]["turn"]["state"] == "done"
    assert {k for _, k in used} == {key} and {s for s, _ in used} == {"FM_MODEL", "FM_LEAD_MODEL"}
    assert not any(key.encode() in f.read_bytes() for f in tmp_path.iterdir())


def test_chat_from_before_the_team_still_opens_and_is_remembered(tmp_path, stand_in):
    chat = str(uuid.uuid4())
    db = sqlite3.connect(tmp_path / "c.db")
    db.executescript("""
        CREATE TABLE chats (id TEXT PRIMARY KEY, title TEXT, created REAL, updated REAL);
        CREATE TABLE turns (id INTEGER PRIMARY KEY, chat_id TEXT, question TEXT, reply TEXT,
            calls TEXT, status TEXT, state TEXT, created REAL);""")
    db.execute("INSERT INTO chats VALUES (?, 'old', 1, 1)", [chat])
    db.execute("INSERT INTO turns VALUES (1, ?, 'an old question', 'an old reply', '[]', '', 'done', 1)", [chat])
    db.commit()
    db.close()
    page = client(tmp_path / "c.db", stand_in)
    assert page.get(f"/api/chats/{chat}").json()["turns"][0]["reply"] == "an old reply"
    ask(page, chat, "new")
    assert any("an old question" in json.dumps(request) for request in stand_in.seen)


def test_the_page_can_draw_formulas_without_the_internet(tmp_path, stand_in):
    page = client(tmp_path / "c.db", stand_in)
    html, css = page.get("/").text, page.get("/static/katex/katex.min.css").text
    assert not re.findall(r'(?<!<a )(?:src|href)="https?:', html)  # a link loads nothing until it is clicked
    for file in re.findall(r"url\(([^)]*)\)", css) + ["katex.min.js"]:
        assert page.get("/static/katex/" + file).status_code == 200, file


def test_nothing_a_user_or_the_model_sees_names_the_exam_or_its_questions(tmp_path, stand_in):
    page = client(tmp_path / "c.db", stand_in)
    ask(page, uuid.uuid4(), "first question")
    sent = json.dumps(stand_in.seen)  # the prompts and tool descriptions of the lead and the specialist
    from team import SECTIONS, WORKING, CONVENTIONS, TEACHING
    from tutor import CONVENTIONS as OLD, SUBJECT, stage_parts
    tools, rules = stage_parts(4)
    prompts = [*WORKING, *CONVENTIONS, *TEACHING, *OLD, SUBJECT, *rules, *(r for s in SECTIONS for r in s.rules)]
    docs = [t.__doc__ for t in [*tools, *(t for s in SECTIONS for t in s.tools)]]
    for text in [page.get("/").text, page.get("/api/about").text, sent, *prompts, *docs]:
        assert not re.search(r"SOA|Society of Actuaries|Exam FM|FM-24|sample question", text)
