"""Find OEIS sequences with computational headroom left in them.

The OEIS marks sequences whose author wants more terms with the keyword `more`.
There were 26,751 of them on 30 August 2026. Almost all are unattackable: probable-prime
searches owned by specialists with optimised software, or famous problems that have had
supercomputers pointed at them for decades. This module finds the residue -
sequences that stopped early because somebody's brute force ran out of patience,
not because the problem is hard.

Two things had to be got right, and both were got wrong first.

**The search API cannot do this.** It caps pagination at start=200, so it will
not enumerate a 19,113-result query however politely you ask. The OEIS's own
export on GitHub carries every entry, and a commit of it names the same entries
for good. So a survey is made from one commit, says which, and can be repeated
to the byte.

**Few terms means HARD, not neglected - unless the terms are also small.** A
first pass keyed on term count alone and returned Dedekind numbers, posets and
polycubes: every one famous, every one hopeless. Those sequences are short
because the answers explode. The signal that actually separates neglect from
difficulty is the magnitude of the last published term. A counting sequence that
stops after twelve terms at a value of forty thousand did not stop because the
answer got big.

**And that inference only holds if the sequence grows.** Counts of maximum-size
objects oscillate violently - A375299, longest winning paths in n X n Hex, runs
`... 1298, 83648, 16631833, 70630` - so for those the last term measures nothing
at all. Checked against the authoritative %S/%T lines: the data is real, the
assumption was wrong. Monotonicity is therefore a filter criterion, not a
cosmetic preference.
"""
from __future__ import annotations

import json
import re
import subprocess
import tarfile
from typing import BinaryIO

from . import USER_AGENT
from .verify import read_fields

# The export of verify.py, all of it: add a commit, or `main` for the newest. About 200 MB.
ARCHIVE = "https://codeload.github.com/oeis/oeisdata/tar.gz/"

# Language marking a counting problem with a finite, checkable answer.
ENUMERATIVE = re.compile(r"\bnumber of\b|\bnumber\s+of\s+ways\b|\benumerat", re.I)

# Structures where a transfer matrix, a DP over a boundary, or canonical
# generation is the standard weapon and brute force is what usually got
# published.
STRUCTURE = re.compile(
    r"\bpolyomino|\btiling|\blattice\b|\bwalks?\b|\bpaths?\b|\bgraphs?\b|"
    r"\btrees?\b|\bposets?\b|\bmatri(?:x|ces)\b|\bpermutations?\b|"
    r"\bpartitions?\b|\bnecklaces?\b|\bpolygons?\b|\bgrid\b|\btableaux\b|"
    r"\bself-avoiding\b|\bhypergraph|\bset\s+partitions?\b|\bcompositions?\b|"
    r"\bcolou?rings?\b|\bcircuits?\b|\bcodes?\b|\barrangements?\b", re.I)

# No edge here: prime hunting is a specialist sport, digit chases depend on a
# base rather than a structure, and a triangle read by rows is a 2D array whose
# "terms" are not what this filter thinks they are.
EXCLUDE = re.compile(
    r"\bprime|\bprp\b|\brepunit|\bsemiprime|\bfactor(?:isation|ization)\b|"
    r"\bdecimal expansion\b|\bcontinued fraction\b|\bdigits? of\b|\bMersenne\b|"
    r"\bpseudoprime|\bcomposite\b|\bdivisor|\bbase \d+\b|\bin base\b|"
    r"\bconstant\b|\bTriangle read\b|\bread by (?:rows|antidiagonals)\b|"
    r"\bIrregular triangle\b|\bsquare array\b|\bA\d{6}\b", re.I)

MIN_TERMS, MAX_TERMS = 8, 25
MIN_LAST, MAX_LAST = 1_000, 10 ** 13
MAX_GROWTH = 12.0


def assess(name: str, data: str) -> dict | None:
    """Return a candidate record, or None with no explanation.

    `survey` reports only the sequences that pass, not how many fell out at
    each stage. To see why a particular sequence was dropped, call this on its
    name and data directly.
    """
    if not data or EXCLUDE.search(name):
        return None
    if not (ENUMERATIVE.search(name) and STRUCTURE.search(name)):
        return None
    try:
        terms = [int(x) for x in data.split(",") if x.strip()]
    except ValueError:
        return None
    if not (MIN_TERMS <= len(terms) <= MAX_TERMS):
        return None

    # Growth must be genuine, or "last term is small" means nothing. Ignore the
    # first third: many counting sequences are flat or erratic at tiny n and
    # only settle once the structure has room to exist.
    tail = terms[len(terms) // 3:]
    if any(b <= a for a, b in zip(tail, tail[1:], strict=False)):
        return None
    last = terms[-1]
    if last != max(terms) or not (MIN_LAST <= last < MAX_LAST):
        return None
    ratios = [b / a for a, b in zip(tail, tail[1:], strict=False) if a > 0]
    growth = max(ratios) if ratios else 0.0
    if growth > MAX_GROWTH:
        return None
    return {"n_terms": len(terms), "last": last, "growth": round(growth, 2)}


def scan(archive: BinaryIO) -> dict:
    """The sequences with headroom in one commit of the export, given as its .tar.gz.

    It is read as a stream and never unpacked. GitHub writes the commit into its
    first header; time.txt, the time of the export, is its last file. An archive
    without both is refused: tarfile takes one that was cut off between two files
    for a whole one, and its survey would only be shorter.
    """
    date, n, n_more, out = None, 0, 0, []
    with tarfile.open(fileobj=archive, mode="r|gz") as tar:
        for member in tar:
            tar.members = []             # it would remember all 700,000 files
            path = member.name.partition("/")[2]
            if path != "time.txt" and not re.fullmatch(r"seq/A\d+/A\d+\.seq", path):
                continue
            # errors="replace" is deliberate: a name that renders imperfectly is
            # not a reason to drop a sequence.
            text = tar.extractfile(member).read().decode("utf-8", "replace")
            if path == "time.txt":
                date = text.strip()
                continue
            aid = path[-11:-4]
            fields = read_fields(aid, text)
            n += 1
            n_more += "more" in ",".join(fields["%K"]).split(",")
            name = " ".join(fields["%N"])
            data = "".join(fields["%S"] + fields["%T"] + fields["%U"])
            verdict = assess(name, data)
            if verdict:
                out.append({"id": aid, "name": name, "data": data, **verdict})
        commit = tar.pax_headers.get("comment")
    if not (commit and date):
        raise tarfile.ReadError("the archive is cut off or no export of the OEIS")
    # Headroom ranking: many published terms to validate an implementation
    # against, a small final value, and gentle growth all point the same way.
    out.sort(key=lambda k: (k["last"] / max(k["n_terms"], 1), k["growth"]))
    return {"commit": commit, "date": date, "n_sequences": n, "n_more": n_more, "found": out}


def survey(commit: str) -> dict:
    """`scan` on one commit as GitHub sends it. tarfile.ReadError if it does not all arrive."""
    with subprocess.Popen(["curl", "-sSfL", "-m", "1800", "-A", USER_AGENT, ARCHIVE + commit],
                          stdout=subprocess.PIPE) as curl:
        return scan(curl.stdout)


def write(doc: dict, path: str) -> None:
    # One line for each field, so that a new survey differs from the last one
    # only where it is different.
    lines = [f'"{key}": {json.dumps(value, indent=1)}' for key, value in doc.items()]
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("{" + ",\n".join(lines) + "}\n")
