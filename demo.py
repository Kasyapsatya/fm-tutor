"""Run one stage of the live build.

  python demo.py 1            stage 1, live model
  python demo.py 2 --replay   stage 2, scripted steps, no model and no key
  python demo.py 4 --ask "Your own question"
"""
import argparse
import sys

from tutor import Log, make_tutor, stage_parts

ANNUITY = ("An annuity pays 1,000 a year for 10 years. The first payment is at the end of year 6. "
           "The effective annual rate is 5%. Find the present value.")
LOAN = ("A loan of 100,000 is repaid by 20 level annual payments at an effective rate of 7%. "
        "Find the payment and the balance just after payment 8.")
WORKING = (ANNUITY + " My working: line 1, a(10) at 5% = 7.7217. Line 2, PV = 1000 x 7.7217 x v^6. "
           "Line 3, PV = 5,762.08. Is this right?")

QUESTIONS = {
    1: ["What is the present value of 5,000 due in 7 years at an effective annual rate of 6%?"],
    2: [ANNUITY, LOAN],
    3: ["Payments of 100 at the end of year 5 and 200 at the end of year 10 are together worth 180 today. "
        "Find the effective annual rate."],
    4: [WORKING],
}

# Scripted steps for --replay: the tools really run, but a person wrote the plan.
REPLAY = {
    1: [([("solve_tvm", dict(fv=5000, i=0.06, n=7))], "The present value is 3,325.29.")],
    2: [([("solve_annuity", dict(pmt=1000, n=10, i=0.05)),
          ("solve_tvm", dict(fv=7721.734929, i=0.05, n=5))],
         "The annuity is worth 7,721.73 at year 5, which is 6,050.18 today."),
        ([("solve_loan", dict(pv=100000, i=0.07, n=20)),
          ("outstanding_balance", dict(pv=100000, i=0.07, n=20, k=8))],
         "The payment is 9,439.29 and the balance after payment 8 is 74,973.34.")],
    3: [([("solve_equations", dict(equations=["100*(1+i)**(-5) + 200*(1+i)**(-10) = 180"],
                                   unknowns=["i"], lower=[0.0001], upper=[1]))],
         "The effective annual rate is 6.465%.")],
    4: [([("check_level_payments", dict(amount=1000, first_payment_time=6, number_of_payments=10,
                                        i=0.05, claimed_pv=5762.08))],
         "Line 1 is right. In line 2, a(10) gives a value one year before the first payment. "
         "Which year is that here?")],
}


def replay(stage, number, log):
    steps, reply = REPLAY[stage][number]
    tools = {f.__name__: f for f in stage_parts(stage)[0]}
    for name, inputs in steps:
        log.hook(name, tools[name], inputs)
    return reply


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stage", type=int, choices=[1, 2, 3, 4])
    p.add_argument("--replay", action="store_true", help="scripted steps, no model")
    p.add_argument("--ask", help="your own question (live model only)")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles need this for symbols
    if args.ask and args.replay:
        p.error("--ask needs the live model, so leave out --replay")
    if not args.replay:
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass

    print(f"\nSTAGE {args.stage}" + ("  (scripted replay, no model)" if args.replay else ""))
    print("Tools: " + ", ".join(f.__name__ for f in stage_parts(args.stage)[0]))
    for number, question in enumerate([args.ask] if args.ask else QUESTIONS[args.stage]):
        log = Log()
        print(f"\nQUESTION\n  {question}\n\nLOG")
        if args.replay:
            reply = replay(args.stage, number, log)
        else:
            run = make_tutor(args.stage, log=log).run(question)
            if str(getattr(run.status, "value", run.status)).upper() == "ERROR":
                raise SystemExit(f"\nThe model call failed: {run.content}\nUse --replay as the fallback.")
            reply = run.content
        print(f"\nREPLY\n  {reply}\n\nSTATUS\n  {log.status()}")
        log.save(f"last_log_stage{args.stage}_{number + 1}.json")


if __name__ == "__main__":
    main()
