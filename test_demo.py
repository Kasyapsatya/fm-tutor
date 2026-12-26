"""Run with: python -m pytest -q      (no model and no key needed)"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from checks import check_level_payments, check_loan_balance
from demo import REPLAY, replay
from maths_tools import calculus, evaluate, scan, solve_equations
from tutor import Log, make_tutor, stage_parts


def roots(*args):
    out = solve_equations(*args)
    return out["result"]["solutions"] if "result" in out else out


def test_quadratic_in_v():
    r = roots(["100*(1+i)**(-5) + 200*(1+i)**(-10) = 180"], ["i"], [0.0001], [1])
    assert [x["i"] for x in r] == pytest.approx([0.0646531], abs=1e-6)


def test_quadratic_gives_both_roots():
    r = roots(["200*x**2 + 100*x - 180 = 0"], ["x"], [-5], [5])
    assert [x["x"] for x in r] == pytest.approx([-1.2310708, 0.7310708], abs=1e-6)


def test_two_yields():
    r = roots(["-1000 + 2300/(1+i) - 1320/(1+i)**2 = 0"], ["i"], [0.001], [1])
    assert [x["i"] for x in r] == pytest.approx([0.1, 0.2], abs=1e-6)


def test_repeated_root():
    r = roots(["(x - 0.31234)**2 = 0"], ["x"], [0], [1])
    assert len(r) == 1 and r[0]["x"] == pytest.approx(0.31234, abs=1e-3)


def test_pole_is_not_a_root():
    assert "error" in roots(["1/(x-0.50013) = 0"], ["x"], [0], [1])


def test_simultaneous_linear():
    r = roots(["X*a(10,0.06) + Y*a(20,0.06) = 10000", "Y = 2*X"], ["X", "Y"], [0, 0], [1e6, 1e6])
    assert len(r) == 1
    assert r[0]["X"] == pytest.approx(330.033771, abs=1e-4) and r[0]["Y"] == pytest.approx(660.067543, abs=1e-4)


def test_three_unknowns():
    r = roots(["x+y+z=6", "2*x-y=0", "z-y=1"], ["x", "y", "z"], [0] * 3, [10] * 3)
    assert [r[0][k] for k in "xyz"] == pytest.approx([1, 2, 3])


def test_payment_and_rate_together():
    r = roots(["P*a(10,i) = 7721.734929", "P*s(10,i) = 12577.892536"], ["P", "i"], [1, 0.001], [5000, 0.5])
    assert any(x["P"] == pytest.approx(1000, abs=1e-2) and x["i"] == pytest.approx(0.05, abs=1e-6) for x in r)


def test_bond_yield():
    r = roots(["950 = 40*a(20,j) + 1000*(1+j)**(-20)"], ["j"], [0.0001], [1])
    assert r[0]["j"] == pytest.approx(0.043804, abs=1e-6)


@pytest.mark.parametrize("bad", ['__import__("os").system("id") = 1', "x.real = 1", "[1][0] = 1",
                                 "open('f') = 1", "x", "9**9**9**9 = x", "x = = 1"])
def test_unsafe_or_broken_text_is_refused(bad):
    assert "error" in solve_equations([bad], ["x"], [0], [1])


def method(*args):
    return solve_equations(*args)["result"]["method"]


def test_linear_and_quadratic_equations_are_solved_exactly():
    out = solve_equations(["x + y = 10", "x*y = 21"], ["x", "y"], [0, 0], [10, 10])["result"]
    assert out["solutions"] == [{"x": 3, "y": 7}, {"x": 7, "y": 3}] and out["method"].startswith("exact algebra")
    for args in ((["x**2 - 6*x + 9 = 0"], ["x"], [0], [10]),
                 (["100*(1+i)**(-5) + 200*(1+i)**(-10) = 180"], ["i"], [0], [1]),
                 (["1000*a(2,i) = 1800"], ["i"], [0], [1]),
                 (["X*a(10,0.06) + Y*a(20,0.06) = 10000", "Y = 2*X"], ["X", "Y"], [0, 0], [1e4, 1e4])):
        assert method(*args).startswith("exact algebra")
    assert solve_equations(["x**2 = 2"], ["x"], [0], [2])["result"]["exact_form"] == ["x = sqrt(2)"]


def test_a_yield_is_searched_for_numerically():
    out = solve_equations(["1000*a(20,i) = 12000"], ["i"], [0.001], [1])["result"]
    assert out["method"].startswith("numerical search") and abs(out["solutions"][0]["i"] - 0.05450114) < 1e-8


@pytest.mark.parametrize("equations, names, says", [
    (["x**2 + 1 = 0"], ["x"], "no real solution"),
    (["x = 20"], ["x"], "x = 20"),                                  # outside the range, and it says where
    (["x + y = 1", "2*x + 2*y = 2"], ["x", "y"], "do not fix"),
    (["x + y = 1", "2*x + 2*y = 3"], ["x", "y"], "contradict"),
    (["(x**2 - 1)/(x - 1) = 2"], ["x"], "no real solution"),        # x = 1 would divide by zero
])
def test_says_why_there_is_no_answer(equations, names, says):
    assert says in solve_equations(equations, names, [0] * len(names), [10] * len(names))["error"]


def test_other_maths_tools():
    assert evaluate("1000*a(10,0.05)*1.05**(-5)")["result"]["value"] == pytest.approx(6050.181368, abs=1e-5)
    assert evaluate("1000*(1+i)^2", {"i": 0.05})["result"]["value"] == pytest.approx(1102.5)
    assert calculus("0.04 + 0.01*t", "t", "integral", lower=0, upper=5)["result"]["value"] == pytest.approx(0.325)
    assert calculus("a(10,i)", "i", "derivative", at=0.05)["result"]["value"] == pytest.approx(-37.4988, abs=0.01)
    assert scan("100*a(n,0.05)", "n", 1, 60, "first_at_least", 1000)["result"]["n"] == 15


def test_checks_catch_the_deferral_slip():
    good = check_level_payments(1000, 6, 10, 0.05, 6050.18)["result"]
    slip = check_level_payments(1000, 6, 10, 0.05, 5762.08)["result"]
    assert good["passed"] and not slip["passed"]
    assert check_loan_balance(100000, 0.07, 9439.29, 8, 74973.34)["result"]["passed"]


@pytest.mark.parametrize("stage", [1, 2, 3, 4])
def test_replay_runs(stage):
    for k in range(len(REPLAY[stage])):
        log = Log(show=False)
        assert replay(stage, k, log)
        assert log.calls and all("error" not in c["output"] for c in log.calls)


def test_status_when_no_tool_ran():
    assert "NO TOOL" in Log(show=False).status()


def test_agent_loop_with_a_stand_in_model():
    """The real agent loop, with a local stand-in that returns fixed tool calls."""
    openai_like = pytest.importorskip("agno.models.openai.like")
    plan = [("solve_annuity", dict(pmt=1000, n=10, i=0.05)),
            ("check_level_payments", dict(amount=1000, first_payment_time=6, number_of_payments=10,
                                          i=0.05, claimed_pv=6050.18))]
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            k = len(seen) - 1
            message = {"role": "assistant", "content": "done" if k >= len(plan) else None}
            if k < len(plan):
                message["tool_calls"] = [{"id": f"c{k}", "type": "function", "function": {
                    "name": plan[k][0], "arguments": json.dumps(plan[k][1])}}]
            out = json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": [
                {"index": 0, "message": message, "finish_reason": "stop" if k >= len(plan) else "tool_calls"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        model = openai_like.OpenAILike(id="m", api_key="none", base_url=f"http://127.0.0.1:{server.server_port}/v1")
        log = Log(show=False)
        run = make_tutor(4, model=model, log=log).run("question")
    finally:
        server.shutdown()
    assert run.content == "done"
    assert [c["tool"] for c in log.calls] == ["solve_annuity", "check_level_payments"]
    assert log.status() == "Last check passed."
    offered = {t["function"]["name"] for t in seen[0]["tools"]}
    assert offered == {f.__name__ for f in stage_parts(4)[0]}
    assert "7721.73" in json.dumps(seen[1]["messages"])
