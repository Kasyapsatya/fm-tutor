"""The scoring script, with a local stand-in for the model. No key and no SOA files needed."""
import pytest

import score_team
from test_chat import stand_in  # noqa: F401


def test_finds_the_final_letter():
    assert score_team.letter_in("Answer: A at first.\n\n**Answer: (C)**") == "C"
    assert score_team.letter_in(r"$$\text{Answer: } \textbf{D}$$") == "D"
    assert score_team.letter_in("Answer: none") == score_team.letter_in("The answer is 5") == score_team.letter_in(None) == ""


def test_ranges():
    assert score_team.numbers(["3", "7-9"]) == [3, 7, 8, 9]


def test_scores_saves_and_carries_on(stand_in, tmp_path, capsys):  # noqa: F811
    path = tmp_path / "s.jsonl"
    questions = {n: dict(text=f"Question {n}. Answer: {got}", letter="B") for n, got in ((1, "B"), (2, "C"), (3, "B"))}
    assert score_team.score([1, 2], questions, "m", new_model=stand_in.model, path=path)
    rows = score_team.saved(path)
    assert [(r["question"], r["got"], r["agent"], r["tools"]) for r in rows] == [
        (1, "B", "Annuities", ["level_annuity"]), (2, "C", "Annuities", ["level_annuity"])]
    assert "Question" not in path.read_text()                      # the SOA's text is not kept
    stand_in.fail = True                                            # the request limit is reached
    assert not score_team.score([1, 2, 3], questions, "m", new_model=stand_in.model, path=path, wait=0)
    assert len(score_team.saved(path)) == 2
    stand_in.fail, before = False, len(stand_in.seen)
    assert score_team.score([1, 2, 3], questions, "m", new_model=stand_in.model, path=path)
    assert len(score_team.saved(path)) == 3 and len(stand_in.seen) - before == 3  # only question 3 was asked
    assert "2 of 3 match" in score_team.report(score_team.saved(path))


def test_the_published_letter_is_never_sent(stand_in, tmp_path):  # noqa: F811
    score_team.score([1], {1: dict(text="Text only", letter="E")}, "m", new_model=stand_in.model, path=tmp_path / "s")
    assert not any('"E"' in str(m["content"]) for body in stand_in.seen for m in body["messages"])
