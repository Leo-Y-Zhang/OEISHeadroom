"""Small offline fixtures for the survey's numeric limits and for reading the export."""

import hashlib
import io
import json
import pathlib
import shutil
import subprocess
import tarfile
from unittest import mock

import pytest

from oeisheadroom import __main__ as cli
from oeisheadroom import survey

ROOT = pathlib.Path(__file__).resolve().parents[1]
NAME = "Number of trees on n vertices."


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


COMMIT = "5fa297149d8e7f69eb20a8d6ab59f0386ad375c3"
DATE = "2026-08-30T03:00:56-04:00"
ENTRY = ("%I A000001 #1\n%S A000001 1000,1001,1002,1003,\n%T A000001 1004,1005,\n%U A000001 1006,1007\n"
         f"%N A000001 {NAME}\n%K A000001 nonn,more\n%O A000001 1,1\n")
FILES = {
    "README.md": b"# The OEIS\n",
    "files/A000/a000001.txt": b"%N A000001 a supporting file\n",
    "seq/A000/A000001.seq": ENTRY.encode(),
    "seq/A000/A000002.seq": (b"%S A000002 2,3,5,7\n%N A000002 A bad byte: \xff\n"
                             b"%C A000002 more\n%K A000002 nonn,nomore\n"),
    "time.txt": DATE.encode() + b"\n",
}


def packed(files=FILES, commit=COMMIT):
    """An archive as `git archive` and GitHub write it, with the commit in its first header."""
    blob = io.BytesIO()
    with tarfile.open(fileobj=blob, mode="w:gz", format=tarfile.PAX_FORMAT,
                      pax_headers={"comment": commit} if commit else {}) as tar:
        for name, content in files.items():
            member = tarfile.TarInfo(f"oeisdata-{commit}/{name}")
            member.size = len(content)
            tar.addfile(member, io.BytesIO(content))
    return blob.getvalue()


def test_a_survey_names_its_commit_and_reads_every_entry():
    data = "1000,1001,1002,1003,1004,1005,1006,1007"
    assert survey.scan(io.BytesIO(packed())) == {
        "commit": COMMIT, "date": DATE, "n_sequences": 2, "n_more": 1,
        "found": [{"id": "A000001", "name": NAME, "data": data,
                   "n_terms": 8, "last": 1007, "growth": 1.0}]}


def test_an_archive_cut_off_anywhere_is_no_survey():
    """tarfile takes an archive that ends between two files for a whole one."""
    # Text that hardly compresses, so that the cuts fall between the files and inside them.
    noise = "".join(hashlib.sha256(bytes([i])).hexdigest() for i in range(64)).encode()
    names = [f"seq/A000/A00000{i}.seq" for i in range(1, 6)]
    whole = packed(dict.fromkeys(names, noise) | {"time.txt": DATE.encode()})
    want = survey.scan(io.BytesIO(whole))
    assert want["n_sequences"] == 5
    refused = 0
    for cut in range(0, len(whole), 7):
        try:
            assert survey.scan(io.BytesIO(whole[:cut])) == want
        except tarfile.ReadError:
            refused += 1
    assert refused > 300
    for files, commit in (({n: c for n, c in FILES.items() if n != "time.txt"}, COMMIT),
                          (FILES, None)):
        with pytest.raises(tarfile.ReadError, match="cut off or no export"):
            survey.scan(io.BytesIO(packed(files, commit)))


@pytest.mark.skipif(not shutil.which("curl"), reason="curl is not installed")
def test_the_command_reads_one_commit_and_writes_nothing_when_it_cannot(tmp_path, monkeypatch, capsys):
    (tmp_path / COMMIT).write_bytes(packed())
    monkeypatch.setattr(survey, "ARCHIVE", tmp_path.as_uri() + "/")
    out = tmp_path / "survey.json"
    with mock.patch.object(subprocess, "Popen", wraps=subprocess.Popen) as curl:
        assert cli.main(["survey", "--commit", COMMIT, "--out", str(out)]) == 0
    assert survey.USER_AGENT in curl.call_args.args[0]
    assert "1 of 2 sequences" in capsys.readouterr().out
    before = out.read_bytes()
    assert json.loads(before) == survey.scan(io.BytesIO(packed()))
    assert cli.main(["survey", "--commit", "no-such-commit", "--out", str(out)]) == 1
    assert "no survey" in capsys.readouterr().err
    assert out.read_bytes() == before


def test_the_list_of_august_is_unchanged_and_names_its_commit():
    """The Monday run makes it again from that commit, byte for byte."""
    doc = json.loads((ROOT / "survey.json").read_text(encoding="utf-8"))
    found = doc.pop("found")
    assert doc == {"commit": COMMIT, "date": DATE, "n_sequences": 398784, "n_more": 26751}
    digest = hashlib.sha256(json.dumps(found).encode()).hexdigest()
    assert digest == "3b129cf989a817fe154e5cef2f3a8e24799ac96d47376c9b7b20e508c7f432ed"
