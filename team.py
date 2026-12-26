"""The full tutor: one agent for each section of the syllabus, and a lead who chooses between them.

    lead  ->  time value | annuities | loans | bonds | portfolios  ->  reply

The lead passes the question on and the specialist answers the student directly, so a question costs one extra
model request, not two. Every specialist also has the shared maths tools, because real questions mix sections.
"""
import os
from dataclasses import dataclass

from maths_tools import evaluate, scan, solve_equations
from sections import annuities, bonds, loans, portfolios, time_value
from sections.time_value import convert_interest, equation_of_value

SUBJECT = "Financial Mathematics"  # shown on the page

CONVENTIONS = [
    "Follow these conventions unless the question says otherwise:",
    "- Rates of interest, discount, force, yield and coupon are annual. i is effective, i^(m) and d^(m) are nominal, "
    "d is effective discount, delta is force of interest, v = 1/(1+i).",
    "- Annuity-immediate pays at the end of each period, annuity-due at the start.",
    "- Present value discounts every payment. Current value at a date accumulates earlier payments and discounts later ones.",
    "- A bond is redeemed at par unless a redemption value is given. Coupons are paid as stated, and bonds are valued on "
    "coupon dates only.",
    "- Duration means Macaulay duration and convexity means modified convexity.",
    "- The m-year forward rate deferred t years starts at time t.",
    "- When a loan is refinanced, the old balance is found at the old rate.",
    "- With simple interest, each payment accumulates as 1 + i t, with t counted from that payment.",
]
WORKING = [
    "Set out the timeline first: the times, the amounts, the payment period and the rate per period.",
    "Use a tool for every number. Never calculate in your head. Pass rates as decimals and times in years.",
    "Choose the tool for this section if one fits. Otherwise put the payments on a timeline with equation_of_value, "
    "or write the equation yourself and call solve_equations.",
    "Do not round between steps. Use the unrounded tool results.",
    "Most tools check their own result by a second route. If a tool returns an error or a failed check, go back to the "
    "timeline. After two failures, stop and say what is wrong.",
    "Name only tools that you called. If the question lacks something you need, ask for it.",
]
TEACHING = [
    "If the student shows working, first work out the right value with this section's own tool, because it checks its result "
    "by a second route. evaluate does not. Then find the first wrong line and ask one question about it. Do not give the "
    "corrected number.",
    "If the student only asks a question, give a hint first: the timeline and the equation to write, without the answer. "
    "Give the full solution when the message says 'full solution'.",
    "A full solution has: Timeline, Formula in standard actuarial notation, Working, Answer. If there are answer choices, end with the "
    "letter. If your number matches no choice, say so and recheck the timeline.",
    "A question about a definition or an idea needs no tool. Answer it directly.",
    "Speak of the method, not of where it comes from: do not name an exam, an actuarial body or a question bank.",
]
SHARED = [equation_of_value, solve_equations, evaluate]


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    weight: str
    handles: str
    tools: list
    rules: tuple = ()


SECTIONS = [
    Section("time_value", "Time value of money", "5-15%",
            "interest and discount rates and converting between them, simple and compound interest, force of interest, "
            "inflation and real rates, equations of value for single payments",
            [*time_value.TOOLS, solve_equations, evaluate],
            ("For a force of interest that varies with t, or rates that change, use changing_rates.",)),
    Section("annuities", "Annuities", "20-30%",
            "level, increasing, decreasing and geometric annuities, perpetuities, m-thly and continuous payments, "
            "saving and withdrawal plans",
            [*annuities.TOOLS, time_value.changing_rates, convert_interest, *SHARED, scan],
            ("State whether payments are immediate, due, deferred or continuous before you choose a tool.",
             "If payments are more frequent than their increases, first value one year of payments as a single amount.",
             "When a number of payments must be whole, check the case on each side with scan or evaluate.")),
    Section("loans", "Loans", "15-25%",
            "loan payments, outstanding balance, interest and principal in a payment, drop and balloon payments, "
            "loans with uneven payments, refinancing",
            [*loans.TOOLS, convert_interest, *SHARED],
            ("Use the prospective or the retrospective method for the balance, and say which.",
             "A drop payment comes one period after the last regular payment. A balloon payment is a larger last payment.")),
    Section("bonds", "Bonds", "15-25%",
            "bond price, yield, coupon, redemption and term, book value, premium amortization and discount "
            "accumulation, callable bonds, coupons reinvested at another rate",
            [*bonds.TOOLS, convert_interest, *SHARED],
            ("Compare the coupon Fr with Cj first, and say whether the bond is at a premium or a discount.",
             "For a callable bond every possible end date matters, including maturity. Use callable_bond.",
             "If the par value itself is unknown, write P = Fr a(n,j) + C v^n and use solve_equations.")),
    Section("portfolios", "Portfolios and asset liability management", "20-30%",
            "net present value and yield of a project, spot and forward rates, Macaulay and modified duration, convexity, "
            "first-order price approximations, exact matching, Redington and full immunization",
            [*portfolios.TOOLS, *SHARED],
            ("For a price approximation, say which first-order method the question asks for: modified or Macaulay.",
             "For immunization, state each condition and whether it holds.")),
]


def default_model(setting="FM_MODEL", api_key=None):
    from agno.models.google import Gemini
    return Gemini(id=os.getenv(setting) or os.getenv("FM_MODEL") or "gemini-3.8-flash", api_key=api_key)


def make_specialist(section, model=None, log=None, extra_rules=()):
    from agno.agent import Agent
    return Agent(
        id=section.key, name=section.title, role=f"Answers questions about {section.handles}.",
        model=model or default_model(),
        description=f"You are a tutor for {SUBJECT}, section '{section.title}'.",
        instructions=[*WORKING, *section.rules, *CONVENTIONS, *TEACHING, *extra_rules],
        tools=section.tools, tool_hooks=[log.hook] if log else None, tool_call_limit=10, markdown=False, telemetry=False)


def make_team(new_model=None, new_lead_model=None, log=None, db=None, extra_rules=()):
    """new_model and new_lead_model make a model. Leave them out to use Gemini with your key from .env."""
    from agno.team import Team
    from agno.team.mode import TeamMode
    lead_model = new_lead_model or new_model
    return Team(
        id="fm-tutor", name="FM tutor", mode=TeamMode.route,
        model=lead_model() if lead_model else default_model("FM_LEAD_MODEL"),
        members=[make_specialist(s, new_model() if new_model else None, log, extra_rules) for s in SECTIONS],
        description=f"You lead a team of tutors for {SUBJECT}. You choose who answers.",
        instructions=[
            "Send each message to exactly one member. Never answer it or calculate anything yourself.",
            "Choose by what the question asks for, not by the words it uses. The yield of a bond goes to Bonds, the "
            "duration of a bond goes to Portfolios, the balance of a loan goes to Loans.",
            "If two sections fit, choose the one that holds the harder step. Every member has the general maths tools.",
            "A follow-up such as 'full solution' goes to the member who answered the question before it.",
        ],
        db=db, add_history_to_context=db is not None, num_history_runs=20,
        add_team_history_to_members=db is not None, num_team_history_runs=20,
        determine_input_for_members=False,  # members get the student's own words, not the lead's version
        stream_member_events=True, markdown=False, telemetry=False)


def ask(question):
    """One question from the command line: python team.py "Your question. Full solution." """
    from tutor import Log
    log = Log()
    run = make_team(log=log).run(question)
    print(f"\n{run.content}\n\n{log.status()}")


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv
    load_dotenv()
    sys.stdout.reconfigure(encoding="utf-8")
    ask(" ".join(sys.argv[1:]) or "A 10-year 1000 par bond with 8% semiannual coupons is bought to yield 6% convertible "
                                 "semiannually. Find the price. Full solution.")
