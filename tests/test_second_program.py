"""The comparison with the second program has to notice what it is there to notice."""

import hashlib
import importlib.util
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("compare", ROOT / "second" / "compare.py")
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)


def lines(terms):
    return "".join(f"{n} {value}\n" for n, value in terms.items())


def test_98_of_the_123_new_terms_are_covered():
    assert sum(compare.stated_terms(s, first)[1] for s, first in compare.COVERED.items()) == 98


@pytest.mark.parametrize("sequence", compare.COVERED)
def test_a_wrong_a_missing_and_an_extra_term_are_named(sequence):
    stated, _ = compare.stated_terms(sequence, compare.COVERED[sequence])
    last = max(stated)
    assert compare.differences(stated, lines(stated)) == []
    wrong = compare.differences(stated, lines(stated | {last: stated[last] + 1}))
    assert wrong == [f"a({last}): stated {stated[last]}, counted {stated[last] + 1}"]
    short = {n: value for n, value in stated.items() if n < last}
    assert len(compare.differences(stated, lines(short))) == 1
    assert len(compare.differences(stated, lines(stated | {last + 1: 1}))) == 1
    shifted = {n + 1: value for n, value in stated.items()}
    assert compare.differences(stated, lines(shifted))


@pytest.mark.skipif(not shutil.which("cc"), reason="no C compiler; CI has one")
def test_the_second_program_counts_the_published_terms(tmp_path):
    program = str(tmp_path / "plain_count")
    subprocess.run(["cc", "-O2", "-o", program, str(ROOT / "second" / "plain_count.c")], check=True)
    baseline = json.loads((ROOT / "published.json").read_text(encoding="utf-8"))["sequences"]
    for sequence, first in compare.COVERED.items():
        published = dict(enumerate(baseline[sequence]["data"], first))
        run = subprocess.run([program, sequence, str(max(published))], capture_output=True,
                             text=True, check=True)
        assert compare.differences(published, run.stdout) == []


def test_the_baseline_is_still_the_one_of_30_august():
    """The gate judges the programs by published.json. A newer copy of the OEIS holds this
    repository's own terms, and the gate would go on printing a pass with it."""
    baseline = json.loads((ROOT / "published.json").read_text(encoding="utf-8"))
    terms = {s: record["data"] for s, record in sorted(baseline["sequences"].items())}
    assert sum(map(len, terms.values())) == 153
    digest = hashlib.sha256(json.dumps(terms).encode()).hexdigest()
    assert digest == "2cfe8ab20a8a79780dc2a553708060504add0f89a8900fce466e0636c94455c7"
