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

This opens http://127.0.0.1:8010 on your own computer and uses the team of section agents described below.

- Within a chat, your last 20 questions and their replies go back to the model with each new one.
  A new chat starts with no memory of the others.
- Every chat is saved. Open, rename, search or delete it from the list on the left.
- Chats are kept in `.fm-tutor\chats.db` in your home folder, outside OneDrive, because syncing can lock the file.
  To move it, add `FM_CHATS_DB=path` to `.env`.
- Formulas are drawn in LaTeX style with KaTeX, which is in `static/katex`, so no internet is needed for them.
  Chats saved before this change keep their plain formulas.
- The colours are at the top of `static/index.html`.
- There is no sign-in. It answers only on this computer, so do not put it on a public server as it is.

## The team: one agent for each syllabus section

`team.py` covers the February 2027 Exam FM syllabus. A lead agent passes each question to one of five
specialists, who answers the student directly. Each reply shows which agent answered.

| Section | Tools (in `sections/`) |
|---|---|
| Time value of money | convert_interest, single_payment, equation_of_value, changing_rates, real_interest |
| Annuities | level_annuity, arithmetic_annuity, geometric_annuity |
| Loans | level_loan, varying_loan, refinance_loan |
| Bonds | bond, callable_bond, bond_with_reinvestment |
| Portfolios | npv_and_yield, duration_and_convexity, approximate_price_change, yield_curve, immunization_check, immunize, exact_matching |

All five also have `equation_of_value`, `solve_equations` and `evaluate`, because exam questions mix sections.
Conventions follow the SOA's notation note and study note FM-24-17.

    python team.py "Your question. Full solution."     one question, no chat page
    python soa_checks.py                                the tools against the SOA's published answers

`soa_checks.py` covers 400 of the 456 sample questions that have a published answer. The other 56 ask for a formula or a
definition, compare cases, or lose their formulas in the PDF text. A person wrote those tool calls, so it shows that the
tools are enough, not that the model chooses them correctly. This script tests that, with your key:

    python score_team.py --spread 10     10 questions spread over the set
    python score_team.py 1-20            questions 1 to 20
    python score_team.py --report        the scores so far, by agent

It reads the SOA's sample question and solution PDFs from the folder above this one, sends each question to the team
without the published letter, and compares the two letters. If you reach a daily limit, run the same command again
later and it carries on. Results go to `soa_scores.jsonl`, with no question text.

Each question takes about 3 to 5 model requests: one for the lead, the rest for the specialist. To use another model
for the lead only, add `FM_LEAD_MODEL=model-name` to `.env`.

## Before the session

- Run all four stages with the live model several times. The wording changes from run to run.
- Use a paid key. A saved run of the earlier app failed on a limit of 5 requests a minute.

## Move it to another syllabus

For the four-stage demo, in `tutor.py`, change `SUBJECT`, `SUBJECT_TOOLS`, `CONVENTIONS` and `CHECK_TOOLS`. Stage 1's single tool,
`solve_tvm`, is named in `stage_parts`. The maths tools, tutor rules and log stay as they are.

For the team, write one tools file per section, then change `SUBJECT`, `CONVENTIONS` and `SECTIONS` in `team.py`.

## Files

- `tutor.py`: the agent and its log
- `maths_tools.py`: equation solver, evaluate, calculus, scan
- `algebra.py`: exact answers with SymPy for linear and quadratic equations. Other equations, such as most yields, are
  solved numerically. The tool log on the page names the method.
- `checks.py`: second routes
- `fm_tools/`: unchanged copies of the tools in `ai-actuary/backend/tools`
- `team.py`, `sections/`: the five section agents and their tools
- `soa_checks.py`: the tools against SOA sample questions
- `score_team.py`, `soa_exam.py`: the live team against SOA sample questions, read from your PDFs
- `chat.py`, `static/`: the chat page, its fonts and KaTeX
- `test_demo.py`, `test_chat.py`, `test_sections.py`, `test_score.py`: `python -m pytest -q`, no key needed

python -m notebook Notebooks for starting the Jupiter Server
