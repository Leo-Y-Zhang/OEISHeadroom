"""The comparison with the second program has to notice what it is there to notice."""

import hashlib
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "second" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare, orbit_series = load("compare"), load("orbit_series")
COVERED = compare.LISTED | compare.SERIES


def lines(terms):
    return "".join(f"{n} {value}\n" for n, value in terms.items())


def test_all_123_new_terms_are_covered():
    assert sum(compare.stated_terms(s, first)[1] for s, first in COVERED.items()) == 123


@pytest.mark.parametrize("sequence", COVERED)
def test_a_wrong_a_missing_and_an_extra_term_are_named(sequence):
    stated, _ = compare.stated_terms(sequence, COVERED[sequence])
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
    for sequence, first in compare.LISTED.items():
        published = dict(enumerate(baseline[sequence]["data"], first))
        run = subprocess.run([program, sequence, str(max(published))], capture_output=True,
                             text=True, check=True)
        assert compare.differences(published, run.stdout) == []


@pytest.mark.parametrize("sequence", compare.SERIES)
def test_the_power_series_gives_the_published_terms(sequence):
    baseline = json.loads((ROOT / "published.json").read_text(encoding="utf-8"))["sequences"]
    published = dict(enumerate(baseline[sequence]["data"], 1))
    assert orbit_series.terms(sequence, max(published)) == published


def test_the_sums_over_all_partitions_are_judged_by_known_numbers():
    """A000081 and A000055 as the OEIS has them, at the length the new terms reach."""
    rooted, unrooted = orbit_series.totals(39)
    assert rooted[:8] == [0, 1, 1, 2, 4, 9, 20, 48]
    assert unrooted[:9] == [1, 1, 1, 1, 2, 3, 6, 11, 23]
    assert (rooted[31], unrooted[36]) == (997171512998, 6226306037178)


@pytest.mark.parametrize("name, broken, message", [
    # A formula that forgets the trees with two equal halves.
    ("unrooted", lambda trees, n: {4: 1} if n == 2 else {2: 1}, "there are 2"),
    # A series that loses a term for every n.
    ("factor_lists", lambda total, largest: iter([(1,) * total]), "trees"),
])
def test_the_power_series_stops_on_a_wrong_formula(monkeypatch, name, broken, message):
    monkeypatch.setattr(orbit_series, name, broken)
    with pytest.raises(ArithmeticError, match=message):
        orbit_series.terms("A337114", 6)


def test_a_negative_or_a_fractional_number_of_trees_is_refused():
    assert orbit_series.divide({2: 4, 3: 0}, 2) == {2: 2}
    for series in ({2: -2}, {2: 3}):
        with pytest.raises(ArithmeticError):
            orbit_series.divide(series, 2)


def test_a_wrong_program_fails_the_comparison(tmp_path, capsys, monkeypatch):
    """The whole comparison, with one of the two programs replaced by a liar."""
    monkeypatch.setattr(compare, "LISTED", {})
    monkeypatch.setattr(compare, "ROOT", tmp_path)
    (tmp_path / "second").mkdir()
    for name in ("published.json", "README.md"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    program = tmp_path / "second" / "orbit_series.py"
    terms = {s: compare.stated_terms(s, first)[0] for s, first in compare.SERIES.items()}
    source = "import sys\nfor n, v in {}[sys.argv[1]].items(): print(n, v)\n"
    program.write_text(source.format(terms))
    assert compare.main(sys.executable) == 0
    assert "25 new terms confirmed" in capsys.readouterr().out
    terms["A337114"][36] -= 1
    program.write_text(source.format(terms))
    assert compare.main(sys.executable) == 1
    assert "a(36): stated 14280, counted 14279" in capsys.readouterr().out


def test_the_baseline_is_still_the_one_of_30_august():
    """The gate judges the programs by published.json. A newer copy of the OEIS holds this
    repository's own terms, and the gate would go on printing a pass with it."""
    baseline = json.loads((ROOT / "published.json").read_text(encoding="utf-8"))
    terms = {s: record["data"] for s, record in sorted(baseline["sequences"].items())}
    assert sum(map(len, terms.values())) == 153
    digest = hashlib.sha256(json.dumps(terms).encode()).hexdigest()
    assert digest == "2cfe8ab20a8a79780dc2a553708060504add0f89a8900fce466e0636c94455c7"
