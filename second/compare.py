"""Compare a second program with every number this repository states.

    cc -O2 -o plain_count second/plain_count.c
    python second/compare.py ./plain_count

`plain_count` lists the objects of five sequences one at a time. Listing every tree with 36
vertices is out of reach, so `orbit_series.py` counts those of the other two sequences with a
power series. The numbers they have to print are the baseline in published.json and the new
terms in README.md, which CI holds to the output of the programs in sequences/. Exit status 0
only if all of them are equal.
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
LISTED = {"A319381": 1, "A323586": 0, "A325555": 1, "A325556": 1, "A353403": 0}  # first n
SERIES = {"A337114": 1, "A347414": 1}


def stated_terms(sequence, first):
    """n -> a(n), the published baseline and the new terms, exactly as committed."""
    baseline = json.loads((ROOT / "published.json").read_text(encoding="utf-8"))
    terms = dict(enumerate(baseline["sequences"][sequence]["data"], first))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = re.search(rf"\*\*{sequence}\*\* -- a\((\d+)\)\.\.a\((\d+)\):\s+```\s+([\d,\s]+)```",
                      readme)
    if not block:
        raise ValueError(f"{sequence}: no new terms found in README.md")
    start, end = int(block[1]), int(block[2])
    new = dict(enumerate(map(int, block[3].split(",")), start))
    if start != max(terms) + 1 or max(new) != end:
        raise ValueError(f"{sequence}: the new terms in README.md do not continue the baseline")
    return terms | new, len(new)


def differences(stated, printed):
    """What is wrong with the lines `printed` by the second program; [] if nothing is."""
    counted = {}
    for line in printed.split("\n"):
        if line.strip():
            n, value = map(int, line.split())
            counted[n] = value
    return [f"a({n}): stated {stated.get(n)}, counted {counted.get(n)}"
            for n in sorted(stated.keys() | counted.keys()) if stated.get(n) != counted.get(n)]


def main(program):
    confirmed, failed = 0, False
    series = [sys.executable, str(ROOT / "second" / "orbit_series.py")]
    for sequence, first in (LISTED | SERIES).items():
        stated, new = stated_terms(sequence, first)
        command = [program] if sequence in LISTED else series
        run = subprocess.run([*command, sequence, str(max(stated))], capture_output=True, text=True)
        wrong = differences(stated, run.stdout)
        if run.returncode or wrong:
            failed = True
            print(f"FAIL {sequence}: {run.stderr.strip()} {'; '.join(wrong)}")
        else:
            confirmed += new
            how = "one at a time" if sequence in LISTED else "with a power series"
            print(f"ok   {sequence}: all {len(stated)} terms counted {how}, {new} of them new")
    print(f"{confirmed} new terms confirmed by a second program")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
