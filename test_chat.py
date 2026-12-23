"""The chat page's server, with a local stand-in for the model. No key needed."""
import json
import os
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
                self.send_header("Content-Type", "application/json" if outer.fail else "text/event-stream")
                self.end_headers()
                if outer.fail:
                    self.wfile.write(b'{"error": {"message": "quota used up"}}')
                    return
                last = body["messages"][-1]
                if last["role"] == "tool":
                    asked = [m["content"] for m in body["messages"] if m["role"] == "user"]
                    deltas = [{"content": "You asked: "}, {"content": " / ".join(asked)}]
                else:
                    deltas = [{"tool_calls": [{"index": 0, "id": f"c{len(outer.seen)}", "type": "function", "function": {
                        "name": "check_level_payments", "arguments": json.dumps(dict(
                            amount=1000, first_payment_time=6, number_of_payments=10, i=0.05,
                            claimed_pv=6050.18))}}]}]
                for delta in deltas + [{}]:
                    end = None if delta else ("stop" if last["role"] == "tool" else "tool_calls")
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
    assert [e["type"] for e in events] == ["tool_start", "tool", "text", "text", "done"]
    turn = events[-1]["turn"]
    assert turn["reply"] == "You asked: first question" and turn["status"] == "Last check passed."
    assert turn["calls"][0]["tool"] == "check_level_payments"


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
