"""The team of tutors as a chat page on your own computer.

  python chat.py                 opens http://127.0.0.1:8010
  python chat.py --port 8020     if 8010 is taken

Chats are kept in one SQLite file, by default .fm-tutor/chats.db in your home folder.
Set FM_CHATS_DB to keep it somewhere else.
"""
import argparse
import hashlib
import json
import os
import queue
import sqlite3
import threading
import time
import uuid
import webbrowser
from contextlib import closing
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from demo import LOAN, QUESTIONS
from team import SECTIONS, SUBJECT, default_model, make_team
from tutor import Log

HERE = Path(__file__).parent
CHAT_RULES = [  # the page draws LaTeX
    "Write every formula, symbol and calculation in LaTeX: $...$ inside a sentence, and $$...$$ on its own line for each "
    "main step. Never put a formula in backticks.",
    r"Use standard actuarial notation: $a_{\angl{n} i}$, $\ddot{a}_{\angl{n} i}$, $s_{\angl{n} i}$, $(Ia)_{\angl{n} i}$, $i^{(m)}$, "
    r"$d^{(m)}$, $\delta_t$, $v^n$. Write a percent sign inside a formula as \%.",
    "Write amounts of money without a currency sign, such as 1,000, because $ marks a formula.",
    "This is for the reply only. Tool inputs stay in plain text, such as a(10,0.05).",
]
SAMPLES = [
    {"label": "Time value of money", "text":
        "A fund earns a force of interest of 0.02t for the first 5 years and 6% effective after that. "
        "How much must be deposited now to have 10,000 at the end of year 12?"},
    {"label": "Annuities: check a student's working", "text": QUESTIONS[4][0]},
    {"label": "Loans", "text": LOAN},
    {"label": "Bonds", "text":
        "A 20-year 1,000 par bond pays 7% coupons semiannually. It can be called at 1,050 on any coupon date from the "
        "end of year 10. Find the highest price that guarantees a yield of 5% convertible semiannually."},
    {"label": "Portfolios and immunization", "text":
        "A company must pay 50,000 at the end of year 6. It wants to match this with 3-year and 10-year zero-coupon "
        "bonds, at an effective rate of 5%. How much should it invest in each, and is it immunized?"},
]


class Store:
    """What the page shows: chats and their turns. Agno keeps the tutor's memory in the same file."""

    def __init__(self, path):
        self.path = str(path)
        with self.open() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, title TEXT, created REAL, updated REAL);
                CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, chat_id TEXT, question TEXT, reply TEXT,
                    calls TEXT, status TEXT, state TEXT, created REAL);
                CREATE INDEX IF NOT EXISTS turns_by_chat ON turns (chat_id, id);""")
            if "agent" not in [row["name"] for row in db.execute("PRAGMA table_info(turns)")]:
                db.execute("ALTER TABLE turns ADD COLUMN agent TEXT NOT NULL DEFAULT ''")
            if "owner" not in [row["name"] for row in db.execute("PRAGMA table_info(chats)")]:
                db.execute("ALTER TABLE chats ADD COLUMN owner TEXT NOT NULL DEFAULT ''")
            db.execute("UPDATE turns SET state='error', reply='The app was closed before this reply finished.' "
                       "WHERE state='running'")
            db.commit()

    def open(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return closing(db)

    def read(self, sql, *values):
        with self.open() as db:
            return [dict(row) for row in db.execute(sql, values)]

    def write(self, sql, *values):
        with self.open() as db:
            cursor = db.execute(sql, values)
            db.commit()
            return cursor

    def chats(self, owner):
        return self.read("SELECT * FROM chats WHERE owner=? ORDER BY updated DESC", owner)

    def chat(self, chat_id):
        return next(iter(self.read("SELECT * FROM chats WHERE id=?", chat_id)), None)

    def turns(self, chat_id):
        rows = self.read("SELECT * FROM turns WHERE chat_id=? ORDER BY id", chat_id)
        return [{**row, "calls": json.loads(row["calls"])} for row in rows]

    def start_turn(self, chat_id, question, owner):
        now = time.time()
        title = " ".join(question.split())
        title = title if len(title) <= 60 else title[:60].rsplit(" ", 1)[0] + "..."
        self.write("INSERT OR IGNORE INTO chats (id, title, created, updated, owner) VALUES (?,?,?,?,?)",
                   chat_id, title, now, now, owner)
        self.write("UPDATE chats SET updated=? WHERE id=?", now, chat_id)
        last = self.turns(chat_id)[-1:]
        if last and last[0]["state"] == "error" and last[0]["question"] == question:  # trying again
            self.write("DELETE FROM turns WHERE id=?", last[0]["id"])
        return self.write("INSERT INTO turns (chat_id, question, reply, calls, status, state, created) "
                          "VALUES (?,?,'','[]','','running',?)", chat_id, question, now).lastrowid

    def finish_turn(self, turn_id, reply, calls, status, state, agent):
        self.write("UPDATE turns SET reply=?, calls=?, status=?, state=?, agent=? WHERE id=?",
                   reply, json.dumps(calls), status, state, agent, turn_id)
        return {"id": turn_id, "agent": agent, "reply": reply, "calls": calls, "status": status, "state": state}


def plain(value):
    """Turn a tool result into something every browser can read."""
    return json.loads(json.dumps(value, default=str), parse_constant=str)


def short_problem(text):
    """Model services often send a page of JSON. Keep the sentence a person can use."""
    try:
        return str(json.loads(text)["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return text


def earlier(turns):
    """A chat begun before the team existed: hand its turns over in words, since the team has no memory of it."""
    said = [f"Student: {t['question']}\nTutor: {t['reply']}" for t in turns if t["state"] == "done"][-20:]
    return ["Earlier in this chat:\n" + "\n".join(said)] if said else []


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class Title(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def make_app(db_path, new_model=None, ready=True, model_name="", own_keys=False):
    """own_keys is for a public server: each visitor sends a Google API key and sees only the chats made with it."""
    from agno.db.base import SessionType
    from agno.db.sqlite import SqliteDb
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    store, memory = Store(db_path), SqliteDb(db_file=str(db_path))
    busy, guard = set(), threading.Lock()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    if not own_keys:  # Only this computer may talk to the page, under its own local name.
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/static", StaticFiles(directory=HERE / "static"))

    def visitor_key(x_google_key: str = Header("")):
        if own_keys and len(x_google_key) < 20:  # a short made-up key could be shared by strangers
            raise HTTPException(401, "Enter your Google API key first.")
        return x_google_key if own_keys else ""

    def visitor(key: str = Depends(visitor_key)):
        """Who owns a chat. The key itself is never stored."""
        return hashlib.sha256(key.encode()).hexdigest() if key else ""

    def is_mine(chat_id, owner):
        found = store.chat(chat_id)
        return found is not None and found["owner"] == owner

    def answer(chat_id, turn_id, text, send, key):
        """Runs in its own thread, so the reply is saved even if the page is closed."""
        log = Log(show=False, on_call=lambda call: send({"type": "tool", "call": plain(call)}))
        reply, agent, problem, session = "", "", None, f"team-{chat_id}"
        try:
            known = memory.get_session(session, SessionType.TEAM)
            rules = CHAT_RULES + ([] if known else earlier(store.turns(chat_id)))
            models = (new_model, None) if new_model or not key else (
                lambda: default_model(api_key=key), lambda: default_model("FM_LEAD_MODEL", key))
            team = make_team(*models, log=log, db=memory, extra_rules=rules)
            for event in team.run(text, session_id=session, stream=True, stream_events=True):
                if event.event == "RunStarted":  # a specialist has the question
                    agent = event.agent_name
                    send({"type": "agent", "agent": agent})
                elif event.event == "TeamRunContent" and event.content:
                    reply += str(event.content)
                    send({"type": "text", "text": str(event.content)})
                elif event.event == "ToolCallStarted":
                    send({"type": "tool_start", "tool": event.tool.tool_name})
                elif event.event == "TeamRunCompleted" and event.content:
                    reply = str(event.content)
                elif event.event in ("RunError", "RunCancelled", "TeamRunError", "TeamRunCancelled"):
                    problem = str(getattr(event, "content", None) or "The model call failed.")
        except Exception as error:
            problem = f"{type(error).__name__}: {error}"
        if not problem and not reply.strip():
            problem = "The model sent an empty reply."
        try:
            turn = store.finish_turn(turn_id, short_problem(problem) if problem else reply, plain(log.calls), log.status(),
                                     "error" if problem else "done", agent)
            send({"type": "done", "turn": turn})
        finally:
            with guard:
                busy.discard(chat_id)
            send(None)

    def refuse_if_busy(chat_id):
        if chat_id in busy:
            raise HTTPException(409, "The tutor is still replying in this chat.")

    @app.get("/")
    def page():
        return FileResponse(HERE / "static" / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/about")
    def about():
        return {"subject": SUBJECT, "agents": [s.title for s in SECTIONS], "model": model_name, "ready": ready, "own_keys": own_keys,
                "samples": SAMPLES}

    @app.get("/api/chats")
    def chats(owner: str = Depends(visitor)):
        return store.chats(owner)

    @app.get("/api/chats/{chat_id}")
    def chat(chat_id: str, owner: str = Depends(visitor)):
        if not is_mine(chat_id, owner):
            raise HTTPException(404, "That chat is not here any more.")
        return {**store.chat(chat_id), "turns": store.turns(chat_id)}

    @app.post("/api/chats/{chat_id}/ask")
    def ask(chat_id: uuid.UUID, question: Question, key: str = Depends(visitor_key), owner: str = Depends(visitor)):
        chat_id, text = str(chat_id), question.text.strip()
        if not text:
            raise HTTPException(422, "Type a question first.")
        if store.chat(chat_id) and not is_mine(chat_id, owner):
            raise HTTPException(404, "That chat is not here any more.")
        with guard:
            refuse_if_busy(chat_id)
            busy.add(chat_id)
        try:
            turn_id = store.start_turn(chat_id, text, owner)
            events = queue.Queue()
            threading.Thread(target=answer, args=(chat_id, turn_id, text, events.put, key), daemon=True).start()
        except Exception:
            busy.discard(chat_id)
            raise

        def lines():
            while (event := events.get()) is not None:
                yield json.dumps(event) + "\n"
        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @app.patch("/api/chats/{chat_id}")
    def rename(chat_id: str, new: Title, owner: str = Depends(visitor)):
        store.write("UPDATE chats SET title=? WHERE id=? AND owner=?", new.title.strip() or "Untitled", chat_id, owner)
        return {"ok": True}

    @app.delete("/api/chats/{chat_id}")
    def delete(chat_id: str, owner: str = Depends(visitor)):
        if not is_mine(chat_id, owner):
            return {"ok": True}  # already gone, as far as this visitor can tell
        with guard:
            refuse_if_busy(chat_id)
        memory.delete_session(f"team-{chat_id}")
        memory.delete_session(chat_id)  # chats from before the team
        store.write("DELETE FROM turns WHERE chat_id=?", chat_id)
        store.write("DELETE FROM chats WHERE id=?", chat_id)
        return {"ok": True}

    return app


def main():
    import uvicorn
    from dotenv import load_dotenv
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8010)
    p.add_argument("--no-browser", action="store_true", help="do not open the page for me")
    args = p.parse_args()
    load_dotenv(HERE / ".env")
    db_path = Path(os.getenv("FM_CHATS_DB") or Path.home() / ".fm-tutor" / "chats.db")
    app = make_app(db_path, ready=bool(os.getenv("GOOGLE_API_KEY")),
                   model_name=os.getenv("FM_MODEL") or "gemini-3.8-flash")
    url = f"http://127.0.0.1:{args.port}"
    print(f"\nFM tutor: {url}\nChats are kept in {db_path}\nPress Ctrl+C to stop.\n")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
