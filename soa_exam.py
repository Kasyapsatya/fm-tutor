"""Read the SOA's sample questions and published answers from the PDFs on this computer.

The questions belong to the SOA, so they are read from your own copy and never saved in this folder.
"""
import re
from pathlib import Path

HERE = Path(__file__).parent
# Questions whose formulas come out of the PDF scrambled, found by reading them. load() marks these, and others where
# the text shows a formula was split, as not clean.
SCRAMBLED = {23, 36, 56, 64, 77, 113, 116, 154, 162, 168, 186, 223, 233, 265, 266, 278, 293, 311, 314, 342, 349, 364, 371,
             372, 379, 388, 391, 397, 412, 418, 450, 452}
# The solutions PDF gives these two without the word "Solution".
UNLABELLED = {25: "D", 45: "A"}
NAMES = {"questions": "*exam-fm-sample-questions*.pdf", "solutions": "*exam-fm-sample-solutions*.pdf"}


def _text(kind, folder=None):
    from pypdf import PdfReader
    places = [Path(folder)] if folder else [HERE.parent, HERE]
    found = [f for place in places for f in sorted(place.glob(NAMES[kind]))]
    if not found:
        raise FileNotFoundError(f"Save the SOA sample {kind} PDF in {places[0]}. Its name should end like "
                                f"{NAMES[kind].strip('*')}")
    pages = [page.extract_text() for page in PdfReader(found[0]).pages]
    return "\n".join(re.sub(r"\A\s*\d+\s*\n|\n\s*\d+\s*\Z", "\n", page) for page in pages)


def _pieces(text, pattern):
    """Split at 1., 2., 3., ... taken strictly in order, so a stray number is never read as a question."""
    starts, at, number = {}, 0, 1
    while number <= 600:
        hit = re.compile(pattern.format(number), re.M).search(text, at)
        if not hit:
            break
        starts[number], at = hit, hit.end()
        number += 1
    numbers = list(starts)
    return {n: (starts[n], text[starts[n].end():starts[m].start() if m else len(text)])
            for n, m in zip(numbers, numbers[1:] + [None])}


def load(folder=None):
    """{number: {"text", "choices", "letter", "clean"}}. clean is False if the PDF text lost a formula."""
    keys = {}
    for number, letter in re.findall(r"^\s*(\d+)\.\s*S\s?olution\s*[:.]?\s*([A-E])\b",
                                     _text("solutions", folder), re.M):
        keys.setdefault(int(number), letter)
    out = {}
    for n, (_, body) in _pieces(_text("questions", folder), r"^\s*{}\.\s*(?=\D)").items():
        letter = keys.get(n) or UNLABELLED.get(n, "")
        if letter not in tuple("ABCDE") or not re.search(r"\(E\)", body):
            continue
        body = re.sub(r"[ \t]+", " ", body).strip()
        stem = body[:body.index("(A)")] if "(A)" in body else body
        lines = [line.strip() for line in stem.splitlines() if line.strip()]
        broken = n in SCRAMBLED or "\ufffd" in body or any(len(line) <= 3 for line in lines)
        out[n] = {"text": body, "letter": letter, "clean": not broken,
                  "choices": re.findall(r"^\s*\(([A-E])\)\s*(.*)$", body, re.M)}
    return out
