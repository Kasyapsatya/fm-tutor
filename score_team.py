"""Score the live team on the SOA's own sample questions. This one uses your key.

  python score_team.py 1-20            questions 1 to 20
  python score_team.py 5 40 120-130    a mixture
  python score_team.py --spread 15     15 questions spread over the whole set
  python score_team.py --report        only show the scores so far

The questions are read from your copy of the SOA's PDFs, in the folder above this one. The team never sees the
published letter. Only question numbers, letters and the names of the tools are saved, in soa_scores.jsonl.
Questions already answered by the same model are skipped, so after a daily limit run the same command again.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import soa_exam
from team import make_team
from tutor import Log

SAVED = Path(__file__).parent / "soa_scores.jsonl"
LAST_LINE = "End with one line that has only: Answer: and the letter of the choice. If no choice fits, write Answer: none."


def numbers(words):
    out = []
    for word in words:
        first, _, last = word.partition("-")
        out += range(int(first), int(last or first) + 1)
    return out


def letter_in(reply):
    """The letter in the last line of the form 'Answer: C'. Empty if the reply has none."""
    plain = re.sub(r"\\text(?:bf)?|[*_$(){}\\`]", "", reply or "")
    found = re.findall(r"Answer\s*:\s*([A-E])\b", plain, re.I)
    return found[-1].upper() if found else ""


def ask(question, new_model=None):
    """One question, with no memory of the others."""
    log = Log(show=False)
    run = make_team(new_model=new_model, log=log, extra_rules=[LAST_LINE]).run(question["text"] + "\n\nFull solution.")
    if getattr(run.status, "value", run.status) == "ERROR":
        raise RuntimeError(str(run.content))
    member = next((m for m in run.member_responses if getattr(m, "agent_name", None)), None)
    if member is not None and getattr(member.status, "value", member.status) == "ERROR":
        raise RuntimeError(str(member.content))
    reply = (member.content if member is not None else None) or run.content
    return dict(agent=member.agent_name if member is not None else "none", got=letter_in(str(reply)),
                tools=[c["tool"] for c in log.calls], status=log.status())


def saved(path=SAVED):
    if not Path(path).exists():
        return []
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def report(rows):
    if not rows:
        return "No scores yet."
    lines = []
    for model in sorted({r["model"] for r in rows}):
        mine = {r["question"]: r for r in rows if r["model"] == model}.values()  # the latest try of each question
        right = [r for r in mine if r["got"] == r["published"]]
        lines.append(f"\n{model}: {len(right)} of {len(mine)} match the published answer ({len(right) / len(mine):.0%}).")
        for agent in sorted({r["agent"] for r in mine}):
            part = [r for r in mine if r["agent"] == agent]
            lines.append(f"  {agent}: {sum(r['got'] == r['published'] for r in part)} of {len(part)}")
        wrong = [f"Q{r['question']} ({r['got'] or 'no letter'}, published {r['published']})"
                 for r in mine if r["got"] != r["published"]]
        if wrong:
            lines.append("  Not matched: " + ", ".join(wrong))
        without = [f"Q{r['question']}" for r in mine if not r["tools"]]
        if without:
            lines.append("  Answered without any tool: " + ", ".join(without))
    return "\n".join(lines).strip()


def score(wanted, questions, model, pause=0.0, new_model=None, path=SAVED, wait=60.0):
    """Ask each question once. Stops at the second failure in a row, which is usually a request limit."""
    done, failures = {r["question"] for r in saved(path) if r["model"] == model}, 0
    todo = [n for n in wanted if n not in done]
    for place, n in enumerate(todo, 1):
        row = None
        while row is None:
            try:
                row = ask(questions[n], new_model)
            except Exception as problem:
                failures += 1
                print(f"Q{n}: no answer. {str(problem)[:200]}")
                if failures > 1:
                    print("Stopped. Run the same command later to carry on from here.")
                    return False
                time.sleep(wait)
        failures = 0
        row = dict(question=n, model=model, published=questions[n]["letter"], **row)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        verdict = "ok" if row["got"] == row["published"] else "NO"
        print(f"{place} of {len(todo)}  Q{n}: {verdict}  team {row['got'] or '-'}  published {row['published']}  "
              f"{row['agent']}: {', '.join(row['tools']) or 'no tool'}")
        if place < len(todo):
            time.sleep(pause)
    return True


def main():
    p = argparse.ArgumentParser(description="Score the live team on SOA sample questions.")
    p.add_argument("questions", nargs="*", help="numbers or ranges, such as 7 or 1-20")
    p.add_argument("--spread", type=int, help="this many questions, spread over the whole set")
    p.add_argument("--pause", type=float, default=0, help="seconds between questions, for a limit on requests a minute")
    p.add_argument("--scrambled", action="store_true", help="include questions whose formulas the PDF text lost")
    p.add_argument("--report", action="store_true", help="only show the scores so far")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.report:
        return print(report(saved()))
    if not a.questions and not a.spread:
        return p.print_help()
    from dotenv import load_dotenv
    load_dotenv()
    questions = soa_exam.load()
    usable = [n for n, q in questions.items() if q["clean"] or a.scrambled]
    if a.spread:
        k = max(1, min(a.spread, len(usable)))
        wanted = [usable[i * len(usable) // k] for i in range(k)]
    else:
        asked = numbers(a.questions)
        wanted = [n for n in asked if n in usable]
        left = [n for n in asked if n not in usable]
        if left:
            print("Skipped, because they were withdrawn or their formulas were lost in the PDF text: "
                  + ", ".join(map(str, left)))
    model = os.getenv("FM_MODEL") or "gemini-3.8-flash"
    lead = os.getenv("FM_LEAD_MODEL")
    model += f" (lead {lead})" if lead and lead != model else ""
    score(wanted, questions, model, pause=a.pause)
    print("\n" + report(saved()))


if __name__ == "__main__":
    main()
