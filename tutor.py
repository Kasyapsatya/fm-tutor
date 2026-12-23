"""The tutor agent, built in four stages. Each stage adds one thing."""
import json
import os

from checks import check_level_payments, check_loan_balance
from fm_tools.annuity_tools import solve_annuity
from fm_tools.loan_tools import amortize_loan, outstanding_balance, solve_loan
from fm_tools.tvm_tools import convert_rate, solve_tvm
from maths_tools import calculus, evaluate, scan, solve_equations

# ── What changes for another syllabus ────────────────────────────────────────
SUBJECT = "Financial Mathematics, at the level of SOA Exam FM"
SUBJECT_TOOLS = [solve_annuity, solve_loan, outstanding_balance, amortize_loan, convert_rate]
CONVENTIONS = [
    "Payments are at the end of each period unless the question says otherwise.",
    "Pass rates as decimals, per payment period.",
    "An annuity-immediate is valued one period before its first payment.",
    "solve_tvm uses signs: money paid out is negative, money received is positive.",
]
CHECK_TOOLS = [check_level_payments, check_loan_balance]

# ── What stays the same ──────────────────────────────────────────────────────
MATHS_TOOLS = [solve_equations, evaluate, calculus, scan]
CHECK_NAMES = {f.__name__ for f in CHECK_TOOLS} | {"solve_equations"}

CORE = ["Use a tool for every number. Never calculate in your head.",
        "State the timeline before you choose a tool.",
        "Name only tools that you actually called.",
        "If the question lacks something you need, ask for it."]
SOLVER_RULE = ["If no subject tool fits, write the equation yourself and call solve_equations."]
TUTOR_RULES = ["Before you state a number, check it with a check tool. solve_equations checks itself.",
               "If a check fails, go back to the timeline. After two failures, stop and say so.",
               "If the student shows working, run a check tool on their answer before you reply.",
               "If the student shows working, find the first wrong line and ask one question about it. "
               "Do not give the corrected number.",
               "If the student only asks a question, give a hint first. Give the full solution when "
               "the message says 'full solution'."]


class Log:
    """Every tool call, with its inputs and outputs. This is the evidence."""

    def __init__(self, show=True, on_call=None):
        self.calls, self.show, self.on_call = [], show, on_call

    def hook(self, function_name, function_call, arguments):
        result = function_call(**arguments)
        self.calls.append({"tool": function_name, "inputs": arguments, "output": result})
        if self.show:
            print(f"  {len(self.calls)}  {function_name}({_short(arguments)})")
            print(f"       -> {_short(result)}")
        if self.on_call:
            self.on_call(self.calls[-1])
        return result

    def status(self):
        checks = [c["output"] for c in self.calls if c["tool"] in CHECK_NAMES or "check" in c["output"]]
        if not self.calls:
            return "NO TOOL WAS CALLED. Treat any number as unverified."
        if not checks:
            return "No check was run."
        last = checks[-1]
        ok = "error" not in last and last["result"].get("passed", True)
        if ok and isinstance(last.get("check"), dict):
            ok = last["check"]["passed"]
        return "Last check passed." if ok else "Last check FAILED. The number that was checked is not supported."

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.calls, f, indent=2, default=str, ensure_ascii=False)


def _short(x, limit=230):
    if isinstance(x, dict):
        x = x.get("result", x)
    text = ", ".join(f"{k}={v}" for k, v in x.items()) if isinstance(x, dict) else str(x)
    return text if len(text) <= limit else text[:limit] + " ..."


def stage_parts(stage):
    tools, rules = [solve_tvm], CORE[:]
    if stage >= 2:
        tools += SUBJECT_TOOLS
    if stage >= 3:
        tools += MATHS_TOOLS
        rules += SOLVER_RULE
    if stage >= 4:
        tools += CHECK_TOOLS
        rules += TUTOR_RULES
    return tools, rules


def default_model():
    from agno.models.google import Gemini
    return Gemini(id=os.getenv("FM_MODEL") or "gemini-3.8-flash")


def make_tutor(stage=4, model=None, log=None, db=None, extra_rules=()):
    """Give it a db and it remembers: earlier turns of the same session go back in with each question."""
    from agno.agent import Agent
    tools, rules = stage_parts(stage)
    return Agent(
        name="Tutor",
        model=model or default_model(),
        description=f"You are a tutor for {SUBJECT}.",
        instructions=rules + CONVENTIONS + list(extra_rules),
        tools=tools,
        tool_hooks=[(log or Log()).hook],
        tool_call_limit=8,
        db=db,
        add_history_to_context=db is not None,
        num_history_runs=20,
        markdown=False,
        telemetry=False,  # send no usage data to the framework maker
    )
