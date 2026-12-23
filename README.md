# FM tutor agent: live build in four stages

Each stage adds one thing. Watch the log at every stage: which tool, which inputs, which result.

| Stage | Adds | Question it is shown with |
|---|---|---|
| 1 | Present value of a single payment | 5,000 due in 7 years at 6% |
| 2 | Annuity and loan tools | Deferred annuity, and a loan balance |
| 3 | General maths tools, including the equation solver | A quadratic in v^5 |
| 4 | A second-route check, and tutor rules | A student's wrong working |

## Set up (Windows)

    py -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

Create a file called `.env` in this folder with your own key. Do not share or commit it.

    GOOGLE_API_KEY=your-key
    FM_MODEL=gemini-3.8-flash

## Run

    python demo.py 1                      live model
    python demo.py 4 --ask "Your question"
    python demo.py 2 --replay             fallback: no key, no internet

`--replay` runs the real tools, but a person wrote the plan and the reply. Tell the audience if you use it.

Each run saves its log as `last_log_stage*.json`.

## Chat page

    pip install -r requirements.txt       once more, it has new entries
    python chat.py

This opens http://127.0.0.1:8010 on your own computer and uses the stage 4 tutor.

- Within a chat, your last 20 questions and their replies go back to the model with each new one.
  A new chat starts with no memory of the others.
- Every chat is saved. Open, rename, search or delete it from the list on the left.
- Chats are kept in `.fm-tutor\chats.db` in your home folder, outside OneDrive, because syncing can lock the file.
  To move it, add `FM_CHATS_DB=path` to `.env`.
- The colours are at the top of `static/index.html`.
- There is no sign-in. It answers only on this computer, so do not put it on a public server as it is.

## Before the session

- Run all four stages with the live model several times. The wording changes from run to run.
- Use a paid key. A saved run of the earlier app failed on a limit of 5 requests a minute.

## Move it to another syllabus

In `tutor.py`, change `SUBJECT`, `SUBJECT_TOOLS`, `CONVENTIONS` and `CHECK_TOOLS`. Stage 1's single tool,
`solve_tvm`, is named in `stage_parts`. The maths tools, tutor rules and log stay as they are.

## Files

- `tutor.py`: the agent and its log
- `maths_tools.py`: equation solver, evaluate, calculus, scan
- `checks.py`: second routes
- `fm_tools/`: unchanged copies of the tools in `ai-actuary/backend/tools`
- `chat.py`, `static/`: the chat page and its fonts
- `test_demo.py`, `test_chat.py`: `python -m pytest -q`, no key needed

python -m notebook Notebooks for starting the Jupiter Server
