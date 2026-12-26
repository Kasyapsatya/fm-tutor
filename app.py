"""The chat page as a private demo on Vercel, behind one shared password. On your own computer use chat.py."""
import os
import tempfile
from pathlib import Path

from chat import make_app

if not os.getenv("FM_PASSWORD"):
    raise RuntimeError("Set FM_PASSWORD. Without it, anyone with the link could use the tutor.")

# shortcut: chats sit in this instance's temporary folder and can vanish, use a hosted database to keep them
app = make_app(Path(tempfile.gettempdir()) / "fm-tutor" / "chats.db", ready=bool(os.getenv("GOOGLE_API_KEY")),
               model_name=os.getenv("FM_MODEL") or "gemini-3.8-flash", password=os.environ["FM_PASSWORD"])
