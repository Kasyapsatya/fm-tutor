# FM tutor: agentic AI for Financial Mathematics

Six notebooks that build an AI agent step by step, and a finished tutor app that uses the same ideas. The model reads
the question and chooses the tools. Python functions do the calculations, and every tool call is shown.

- [Notebooks](#notebooks): start here if you are attending the session
- [The tutor app](#the-tutor-app): a chat page with one agent for each section of the syllabus
- [The app in four stages](#the-app-in-four-stages): the same idea built up in the terminal
- [Move it to another syllabus](#move-it-to-another-syllabus)

You need a Gemini API key, free from [AI Studio](https://aistudio.google.com/app/apikey). A free key has limits on
requests per minute and per day.

## Notebooks

Work through them in order. Each one runs on its own.

| Notebook | What you do | Open |
|---|---|---|
| 1. [From a Python function to a tool](Notebooks/01_functions_to_tools.ipynb) | Write names, type hints, a docstring, validation and tests that a model can rely on | [Colab](https://colab.research.google.com/github/Kasyapsatya/fm-tutor/blob/main/Notebooks/01_functions_to_tools.ipynb) |
| 2. [The agent](Notebooks/02_agent_loop_and_memory.ipynb) | Build an agent, read its log, give it memory, and check a structured answer | [Colab](https://colab.research.google.com/github/Kasyapsatya/fm-tutor/blob/main/Notebooks/02_agent_loop_and_memory.ipynb) |
| 3. [Exam maths and checks](Notebooks/03_exam_maths_and_checks.ipynb) | Solve equations that no single formula fits, and check answers by a second route | [Colab](https://colab.research.google.com/github/Kasyapsatya/fm-tutor/blob/main/Notebooks/03_exam_maths_and_checks.ipynb) |
| 4. [More than one agent](Notebooks/04_multi_agent_team.ipynb) | Build a team, and decide when it is worth its cost | [Colab](https://colab.research.google.com/github/Kasyapsatya/fm-tutor/blob/main/Notebooks/04_multi_agent_team.ipynb) |
| 5. [MCP](Notebooks/05_mcp_server.ipynb) | Publish tools once, and connect an agent to them | [Colab](https://colab.research.google.com/github/Kasyapsatya/fm-tutor/blob/main/Notebooks/05_mcp_server.ipynb) |
| 6. [Tests and approval](Notebooks/06_evaluate_and_approve.ipynb) | Score an agent on your own questions, and approve what reaches students | [Colab](https://colab.research.google.com/github/Kasyapsatya/fm-tutor/blob/main/Notebooks/06_evaluate_and_approve.ipynb) |

**In Colab:** click the key icon on the left, add a secret named `GEMINI_API_KEY`, and allow the notebook to use it.
Then run the cells from the top. The first code cell installs what the notebook needs.

**On your own computer:** follow the set-up below, then

    pip install notebook
    python -m notebook Notebooks

## Set up on your own computer

You need Python 3.11 or later.

    git clone https://github.com/Kasyapsatya/fm-tutor.git
    cd fm-tutor
    python -m venv .venv
    .venv\Scripts\activate                on Windows
    source .venv/bin/activate             on macOS or Linux
    pip install -r requirements.txt

Create a file called `.env` in this folder with your own key. Do not share or commit it.

    GOOGLE_API_KEY=your-key
    FM_MODEL=gemini-3.8-flash

`FM_MODEL` sets the model for the app. The notebooks name their own model in the first cells.

## The tutor app

    python chat.py

This opens http://127.0.0.1:8010 on your own computer.

- You get a hint first, and the full solution when you ask for it. If you paste your working, the tutor looks for the
  first wrong line and asks you about it.
- Each reply shows which agent answered, the tools it called, their inputs and results, and whether the last check passed.
- Formulas are drawn in LaTeX style. The page needs no internet for this, only for the model.
- Within a chat, your last 20 questions and their replies go back to the model with each new one. A new chat starts
  with no memory of the others.
- Every chat is saved. Open, rename, search or delete it from the list on the left. Chats are kept in
  `.fm-tutor/chats.db` in your home folder. To move the file, add `FM_CHATS_DB=path` to `.env`.
- `chat.py` has no sign-in. It answers only on your computer, so do not put it on a public server. Use `app.py` for that.

For one question without the page:

    python team.py "Your question. Full solution."

### One agent for each section

A lead agent passes each question to one of five specialists, who answers the student directly.

| Section | Tools (in `sections/`) |
|---|---|
| Time value of money | `convert_interest`, `single_payment`, `equation_of_value`, `changing_rates`, `real_interest` |
| Annuities | `level_annuity`, `arithmetic_annuity`, `geometric_annuity` |
| Loans | `level_loan`, `varying_loan`, `refinance_loan` |
| Bonds | `bond`, `callable_bond`, `bond_with_reinvestment` |
| Portfolios and asset liability management | `npv_and_yield`, `duration_and_convexity`, `approximate_price_change`, `yield_curve`, `immunization_check`, `immunize`, `exact_matching` |

All five also have `equation_of_value`, `solve_equations` and `evaluate`, because real questions mix sections.

A question takes about 3 to 5 model requests: one for the lead, the rest for the specialist. To use another model for
the lead only, add `FM_LEAD_MODEL=model-name` to `.env`.

### How equations are solved

The model writes the equation and `solve_equations` solves it:

- **Linear and quadratic equations** are solved exactly, with algebra in SymPy. This includes a quadratic in a power,
  such as 100v^5 + 200v^10 = 180.
- **Other equations**, such as most yields, are solved by a numerical search.

Each solution is substituted back into the equation, and the tool log names the method. Text from the model is read by a
restricted parser and never run as code.

## Private demo on Vercel

`app.py` serves the same page behind one shared password. In the Vercel project, set these environment variables:

    GOOGLE_API_KEY=your-key
    FM_PASSWORD=a long random password

Sign in with the user name `demo` and that password. Everyone who signs in shares one chat list, and chats are temporary:
they can disappear at any time. Set a spending limit on the key.

## The app in four stages

This version runs in the terminal. Each stage adds one thing, so you can see what it changes in the log.

| Stage | Adds | Question it is shown with |
|---|---|---|
| 1 | Present value of a single payment | 5,000 due in 7 years at 6% |
| 2 | Annuity and loan tools | Deferred annuity, and a loan balance |
| 3 | General maths tools, including the equation solver | A quadratic in v^5 |
| 4 | A second-route check, and tutor rules | A student's wrong working |

    python demo.py 1                      live model
    python demo.py 4 --ask "Your question"
    python demo.py 2 --replay             no key and no internet

`--replay` runs the real tools, but a person wrote the plan and the reply. Each run saves its log as
`last_log_stage*.json`.

## Move it to another syllabus

- **The team:** write one tools file for each section, then change `SUBJECT`, `CONVENTIONS` and `SECTIONS` in `team.py`,
  and the starter questions in `chat.py`.
- **The four stages:** change `SUBJECT`, `SUBJECT_TOOLS`, `CONVENTIONS` and `CHECK_TOOLS` in `tutor.py`. Stage 1's
  single tool, `solve_tvm`, is named in `stage_parts`.

The maths tools, the tutor rules and the log stay as they are.

## Main files

- `Notebooks/`: the six notebooks
- `app.py`: the chat page for Vercel, with a password
- `chat.py`, `static/`: the chat page, its fonts, its colours (at the top of `static/index.html`) and KaTeX
- `team.py`, `sections/`: the lead, the five section agents and their tools
- `maths_tools.py`, `algebra.py`: the equation solver and other general maths tools
- `demo.py`, `tutor.py`, `checks.py`, `fm_tools/`: the four-stage version
- `python -m pytest -q` runs the tests. They need no key.
