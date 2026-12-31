"""Small offline fixtures for the survey's numeric limits and dump parser."""

import gzip
import hashlib
import importlib.util
import json
import pathlib

import pytest

from oeisheadroom import survey

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAME = "Number of trees on n vertices."
HEAD = b"# OEIS Sequence Names (http://oeis.org/names.gz)\n# Last Modified: December 30 05:16 UTC 2026\n"


@pytest.mark.parametrize("count, last, accepted", [
    (7, 1000, False), (8, 1000, True), (25, 1000, True), (26, 1000, False),
    (8, 999, False), (8, 1001, True),
])
def test_term_count_and_lower_magnitude_endpoints(count, last, accepted):
    data = ",".join(map(str, range(last - count + 1, last + 1)))
    result = survey.assess(NAME, data)
    assert (result is not None) == accepted
    if accepted:
        assert result == {"n_terms": count, "last": last, "growth": 1.0}


def test_growth_cap_is_inclusive_and_compared_before_rounding():
    result = survey.assess(NAME, "100,200,300,400,500,6000,6001,6002")
    assert result == {"n_terms": 8, "last": 6002, "growth": 12.0}
    assert survey.assess(NAME, "100,200,300,400,500,6001,6002,6003") is None


def test_a_large_early_peak_is_not_hidden_by_a_growing_tail():
    assert survey.assess(NAME, "1,0,100,200,400,800,1600,3200") is not None
    assert survey.assess(NAME, "9000,0,100,200,400,800,1600,3200") is None


def test_load_joins_by_id_and_removes_only_dump_delimiters(tmp_path):
    names = tmp_path / "names.gz"
    stripped = tmp_path / "stripped.gz"
    names.write_bytes(gzip.compress(
        b"# header\nA000001 Number of trees.\nA000002 Name with a bad byte: \xff\n"))
    stripped.write_bytes(gzip.compress(
        b"# header\nA000003 ,99,\nA000001 ,1,-2,300,\n"))
    result = survey.load({"names": names, "stripped": stripped})
    assert result == {
        "A000001": {"id": "A000001", "name": "Number of trees.", "data": "1,-2,300"},
        "A000002": {"id": "A000002", "name": "Name with a bad byte: \ufffd"},
    }


def test_the_survey_says_which_files_it_was_made_from(tmp_path, monkeypatch):
    names, stripped = tmp_path / "names.gz", tmp_path / "stripped.gz"
    names.write_bytes(gzip.compress(HEAD + f"A000001 {NAME}\nA000002 Primes.\n".encode()))
    stripped.write_bytes(gzip.compress(HEAD.replace(b"30 05:16", b"29 23:59")
                                       + b"A000001 ,1000,1001,1002,1003,1004,1005,1006,1007,\n"))
    monkeypatch.setattr(survey, "download", lambda _: {"names": names, "stripped": stripped})
    survey.write(survey.survey(str(tmp_path)), str(tmp_path / "survey.json"))
    doc = json.loads((tmp_path / "survey.json").read_text(encoding="utf-8"))
    assert doc["sources"] == {
        "names.gz": {"last_modified": "December 30 05:16 UTC 2026",
                     "sha256": hashlib.sha256(names.read_bytes()).hexdigest()},
        "stripped.gz": {"last_modified": "December 29 23:59 UTC 2026",
                        "sha256": hashlib.sha256(stripped.read_bytes()).hexdigest()}}
    assert doc["n_sequences"] == 2
    assert [found["id"] for found in doc["found"]] == ["A000001"]


def test_a_file_without_a_date_is_refused(tmp_path):
    path = tmp_path / "names.gz"
    path.write_bytes(gzip.compress(b"# a header\nA000001 Last Modified: never.\n"))
    with pytest.raises(ValueError, match="names.gz does not say when"):
        survey.identify(str(path))


def test_the_list_of_august_is_unchanged_and_claims_no_source():
    """Nobody wrote down what it was made from, and nobody can find out."""
    doc = json.loads((ROOT / "survey.json").read_text(encoding="utf-8"))
    assert doc["sources"] is None
    digest = hashlib.sha256(json.dumps(doc["found"]).encode()).hexdigest()
    assert digest == "3b129cf989a817fe154e5cef2f3a8e24799ac96d47376c9b7b20e508c7f432ed"


def test_the_readme_takes_the_source_of_the_list_from_the_file():
    spec = importlib.util.spec_from_file_location("make_readme", ROOT / "make_readme.py")
    make_readme = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(make_readme)
    assert "cannot be made again" in make_readme.survey_source(None)
    source = {"last_modified": "December 30 05:16 UTC 2026", "sha256": "0" * 64}
    text = make_readme.survey_source({"names.gz": source, "stripped.gz": source})
    assert "`names.gz` of December 30 05:16 UTC 2026" in text
    assert "again" not in text
