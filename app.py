"""The chat page on Vercel. Each visitor brings their own Google API key. On your own computer use chat.py."""
import os
import tempfile
from pathlib import Path

from chat import make_app

# shortcut: chats sit in this instance's temporary folder and can vanish, use a hosted database to keep them
app = make_app(Path(tempfile.gettempdir()) / "fm-tutor" / "chats.db", own_keys=True,
               model_name=os.getenv("FM_MODEL") or "gemini-3.8-flash")
