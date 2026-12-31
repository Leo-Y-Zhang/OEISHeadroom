"""The gate. Nothing in this repository is a claim until this passes.

An extension to an OEIS sequence is worth exactly nothing unless the program
that produced it also reproduces every term the OEIS already publishes. That is
the whole argument: agreeing with twenty-five published values by luck is not
possible, so exact agreement is proof that the definition was understood, and
disagreement on even one value proves it was not.

So the check runs in this order and refuses to skip a step:

  1. The module's PUBLISHED list must match the snapshot taken from OEIS. This
     catches a module that quietly edited the published data to fit its output.
  2. The module must recompute those published terms exactly. This catches a
     wrong implementation.
  3. Only then is anything past the published data reported as an extension.

Two design decisions worth defending. Verification is DEFAULT-DENY: a module
that fails to import, or whose terms() raises, or that has no snapshot, is a
FAILURE and never a skip - an unrunnable check and a passing check must not look
alike. And the published data is snapshotted to a file with the date it was
fetched, so `verify` works offline and in CI. A verifier that silently needs the
network is a verifier that silently stops running.

That snapshot is now FROZEN, and the freeze is the whole argument rather than
housekeeping. All seven extensions have since been accepted by the OEIS, so what
oeis.org publishes today already contains this repository's own output. Re-fetch
it into the baseline and step 2 above stops being a test: the program would be
recomputing numbers it supplied, and agreeing with itself is worth nothing. The
baseline stays at the pre-submission data -- 153 terms this repository had no
hand in -- and `snapshot` refuses to overwrite it without --force.

What the live data is good for is a different check, and one that could not run
until the terms were accepted: `verify --live` confirms OEIS now publishes
exactly the terms computed here. Disagreement there is not drift to note, it is
a wrong value sitting in the OEIS under the author's name, or a wrong value
here. See confirm_one for the four ways that can go.
"""
from __future__ import annotations

import collections
import dataclasses
import datetime
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import time

from . import USER_AGENT

# The OEIS Foundation's own export, (c) The OEIS Foundation Inc., CC BY-SA 4.0.
EXPORT = "https://raw.githubusercontent.com/oeis/oeisdata/main"
# It is pushed once a day, but not always: the longest gap between two of its 1,378 commits
# from February 2023 to December 2026 is 133 hours. Seven days leave room for that, and are
# the time between two of the Monday runs that depend on it.
EXPORT_MAX_AGE = datetime.timedelta(days=7)
OEIS_PAUSE = 10  # seconds between two requests to oeis.org, as its robots.txt asks


@dataclasses.dataclass
class Result:
    seq_id: str
    ok: bool
    reason: str
    n_published: int = 0
    n_computed: int = 0
    new_terms: list[int] = dataclasses.field(default_factory=list)
    seconds: float = 0.0
    offset: int = 0

    @property
    def n_new(self) -> int:
        return len(self.new_terms)


def _fetch_failed(url: str, why: str) -> None:
    """Say why a fetch failed. The verdict is UNREACHABLE either way, but that
    alone does not say whether to retry, change the client or ask the OEIS, so
    the reason goes to stderr, which is where a CI log will show it."""
    print(f"  fetch failed: {url}: {why}", file=sys.stderr)


def _get(url: str, timeout: int) -> bytes | None:
    """GET a URL with curl, following redirects. None on any failure, an HTTP
    error status included."""
    try:
        out = subprocess.run(["curl", "-s", "-S", "-f", "-L", "-A", USER_AGENT, url],
                             capture_output=True, timeout=timeout)
    except (subprocess.SubprocessError, OSError) as exc:
        _fetch_failed(url, repr(exc))
        return None
    if out.returncode != 0:
        _fetch_failed(url, out.stderr.decode("utf-8", "replace").strip()
                      or f"curl exited {out.returncode}")
        return None
    return out.stdout


def fetch_entry(seq_id: str, timeout: int = 60) -> str | None:
    """One OEIS entry as text, from the official export. None on any failure.

    robots.txt of oeis.org keeps programs out of its search. The export on
    GitHub holds every entry in the internal format, as it was when the export
    was made; `confirm_export` looks at when that was.
    """
    body = _get(f"{EXPORT}/seq/{seq_id[:4]}/{seq_id}.seq", timeout)
    return None if body is None else body.decode("utf-8", "replace")


@dataclasses.dataclass
class Entry:
    offset: int
    data: list[int]
    has_bfile: bool


def read_fields(seq_id: str, text: str) -> dict[str, list[str]]:
    """An entry in the internal format, "%X A000001 ..." on every line, by its tags."""
    fields = collections.defaultdict(list)
    for line in text.splitlines():
        tag, _, rest = line.partition(" ")
        number, _, content = rest.partition(" ")
        if tag.startswith("%") and number == seq_id:
            fields[tag].append(content.strip())
    return fields


def parse_entry(seq_id: str, text: str) -> Entry:
    """What is checked of an entry.

    The DATA field is on the lines %S, %T and %U, and each but the last ends
    with a comma, so an entry cut off between them is an error here, not a
    shorter list. ValueError for anything that is not this entry, whole.
    """
    fields = read_fields(seq_id, text)
    data = "".join(fields["%S"] + fields["%T"] + fields["%U"])
    if not data or not fields["%O"]:
        raise ValueError(f"no DATA and offset of {seq_id} in {text[:60]!r}")
    return Entry(int(fields["%O"][0].split(",")[0]), [int(x) for x in data.split(",")],
                 any(f"/{seq_id}/b{seq_id[1:]}.txt" in link for link in fields["%H"]))


def fetch_published(seq_id: str) -> list[int] | None:
    """The DATA field of a sequence today. None on any failure."""
    text = fetch_entry(seq_id)
    try:
        return None if text is None else parse_entry(seq_id, text).data
    except ValueError as exc:
        _fetch_failed(seq_id, str(exc))
        return None


def fetch_bfile(seq_id: str, timeout: int = 60) -> str | None:
    """The b-file somebody uploaded for a sequence, as text. None on any failure.

    An extension too long for the DATA field is published there, so it is the
    only place the end of one can be checked. The export holds a pointer to a
    b-file and not the file, so this one comes from oeis.org, which allows it
    and asks for ten seconds between two requests.
    """
    time.sleep(OEIS_PAUSE)
    body = _get(f"https://oeis.org/{seq_id}/b{seq_id[1:]}.txt", timeout)
    return None if body is None else body.decode("utf-8-sig", "replace")


class _FromSource(importlib.machinery.SourceFileLoader):
    """Compile a module from its file as it is now, never from __pycache__.

    A cached .pyc is reused whenever the source's size and whole-second mtime
    match the ones it recorded, so an edit of the same length made within the
    same second would have the gate grade the previous version of the code.
    """

    def get_code(self, fullname):
        return self.source_to_code(self.get_data(self.path), self.path)


def load_module(path: str):
    name = os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(
        name, path, loader=_FromSource(name, path))
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_one(path: str, snapshot: dict, extend_to: int | None = None) -> Result:
    seq_id = os.path.splitext(os.path.basename(path))[0].upper()
    started = time.time()
    try:
        mod = load_module(path)
        published = list(mod.PUBLISHED)
        offset = int(mod.OFFSET)
    except Exception as exc:                                  # noqa: BLE001
        return Result(seq_id, False, f"module will not load: {exc!r}")

    if not published:
        return Result(seq_id, False, "module declares no published terms")

    # 1. Does the module agree with OEIS about what OEIS says?
    snap = snapshot.get(seq_id, {}).get("data")
    if snap is None:
        return Result(seq_id, False,
                      "no snapshot of the published data; run `snapshot` first",
                      len(published))
    if list(snap) != published:
        return Result(seq_id, False,
                      f"module's PUBLISHED disagrees with the OEIS snapshot "
                      f"({len(published)} vs {len(snap)} terms)", len(published))

    # 2. Does it reproduce them, and get as far as it says it can?
    #
    # EXTEND_TO is the index the module claims to reach. It matters that the
    # gate recomputes up to it rather than reading a stored answer: a list of
    # new terms sitting in a file is a number somebody typed, while a list the
    # verifier just derived is a result. Modules set it to what runs in CI
    # time, so the published extension is the reproducible one.
    declared = getattr(mod, "EXTEND_TO", None)
    if extend_to is None and declared is not None:
        extend_to = int(declared)
    target = extend_to if extend_to is not None else offset + len(published) - 1
    try:
        got = list(mod.terms(target))
    except Exception as exc:                                  # noqa: BLE001
        return Result(seq_id, False, f"terms() raised: {exc!r}", len(published))
    elapsed = time.time() - started

    if len(got) < len(published):
        return Result(seq_id, False,
                      f"returned {len(got)} terms, fewer than the {len(published)} "
                      f"published", len(published), len(got), [], elapsed)

    # terms(n) is defined to return a(OFFSET)..a(n), so a module asked for an
    # index must deliver up to it. Without this a module could declare
    # EXTEND_TO far ahead, return only the published range, and pass with zero
    # new terms -- correct-looking, silently under-delivering, and impossible to
    # tell apart from a sequence that genuinely resists extension.
    expected = target - offset + 1
    if len(got) != expected:
        return Result(seq_id, False,
                      f"asked for a({offset})..a({target}) = {expected} terms, "
                      f"returned {len(got)}", len(published), len(got), [],
                      elapsed)

    head = got[:len(published)]
    if head != published:
        bad = next(i for i, (a, b) in enumerate(zip(head, published, strict=True)) if a != b)
        return Result(seq_id, False,
                      f"disagrees with OEIS at a({offset + bad}): computed "
                      f"{head[bad]}, published {published[bad]}",
                      len(published), len(got), [], elapsed)

    # 3. Everything past the published data is the contribution.
    return Result(seq_id, True, "reproduces every published term",
                  len(published), len(got), got[len(published):], elapsed, offset)


def check_all(seq_dir: str, snapshot_path: str,
              extend_to: dict[str, int] | None = None) -> list[Result]:
    snapshot = {}
    if os.path.exists(snapshot_path):
        with open(snapshot_path, encoding="utf-8") as fh:
            snapshot = json.load(fh).get("sequences", {})
    paths = sorted(os.path.join(seq_dir, f) for f in os.listdir(seq_dir)
                   if f.startswith("a") and f.endswith(".py"))
    out = []
    for p in paths:
        sid = os.path.splitext(os.path.basename(p))[0].upper()
        out.append(check_one(p, snapshot, (extend_to or {}).get(sid)))
    # Default-deny the other way round too: a sequence the snapshot names and no
    # module computes is an unchecked claim, not one fewer sequence to check.
    for sid in sorted(set(snapshot) - {r.seq_id for r in out}):
        out.append(Result(sid, False, "in the snapshot, but no module computes it",
                          len(snapshot[sid].get("data") or [])))
    return out


def snapshot(seq_dir: str, out_path: str) -> dict:
    """Record what OEIS publishes, so verification is reproducible."""
    ids = sorted(os.path.splitext(f)[0].upper() for f in os.listdir(seq_dir)
                 if f.startswith("a") and f.endswith(".py"))
    seqs, failed = {}, []
    for sid in ids:
        data = fetch_published(sid)
        if data is None:
            failed.append(sid)
        else:
            seqs[sid] = {"data": data, "n_terms": len(data)}
        time.sleep(1)                         # be a polite client
    doc = {"fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": f"{EXPORT}/seq/<A000>/<A-number>.seq",
           "sequences": seqs}
    if failed:
        doc["failed"] = failed
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")
    return doc


# --------------------------------------------------------------------------
# Confirmation: does the OEIS now publish what this repository computed?
#
# Before the extensions were accepted this check did not exist, and `--live`
# only asked whether the snapshot had gone stale. Acceptance inverts the
# question. The terms are out there now, under a human author's name, and the
# failure mode worth catching is no longer "OEIS moved" but "what got published
# is not what was computed" -- an editor trimming a term, a b-file pasted a line
# off, a submission built from a stale run. Nobody would notice that from the
# inside: this repository would keep passing its own gate while the OEIS carried
# a wrong value attributed to it.
#
# So the live data is compared against the frozen baseline PLUS the terms the
# gate just recomputed, and every way that can disagree gets its own verdict
# rather than one undifferentiated "drift". "The live data" is the entry in the
# OEIS's official export: its offset and its DATA field. Where somebody uploaded
# a b-file, that is checked as well: an extension longer than DATA_CAP is
# published there, and it carries its own indices to get wrong.
#
#   CONFIRMED   OEIS carries some or all of this repository's terms, all equal.
#   AHEAD       all of them, and more past them -- somebody extended further.
#   PENDING     still only the baseline. Submitted-not-yet-approved looks like
#               this, and so does never-submitted; it is not a failure.
#   CONFIRMED / AHEAD / PENDING are the three states that are not a problem.
#   MISSING     fewer of our terms than accepted.json says the OEIS accepted.
#               They were there once, so this is no longer PENDING.
#   MISMATCH    OEIS and this repository disagree on a term past the baseline.
#   REVISED     OEIS changed a term, or the offset, the gate verified against. The
#               baseline is no longer what the OEIS says, so the evidence needs
#               re-reading by a human before anything here is a claim again.
#   UNREACHABLE could not fetch or read. Default-deny: not confirmed is not
#               confirmed.
#
# All of that is about the entries as the export has them, and an export that
# stands still goes on showing terms that the OEIS has taken out. So the export
# has a verdict of its own, by its date: CURRENT, or STALE, which fails the run.
# --------------------------------------------------------------------------

LIVE_OK = ("CONFIRMED", "AHEAD", "PENDING", "CURRENT")

# When the DATA field and the b-file both fail, the verdict reported is the one
# a human most needs to act on.
LIVE_SEVERITY = ("MISMATCH", "REVISED", "UNREACHABLE")

# The OEIS shows the DATA field as about three lines, roughly 260 characters of
# comma-separated terms; past that an extension has to travel as a b-file (a
# plain "n a(n)" text file linked from the entry). This is a display limit read
# off the rendered entries, not a validated field width, so it is used only to
# say which extensions certainly need a b-file -- never to conclude that one
# without a b-file would be refused. A b-file is welcome at any length.
DATA_CAP = 260


@dataclasses.dataclass
class LiveResult:
    seq_id: str
    status: str
    detail: str
    n_live: int = 0
    n_confirmed: int = 0

    @property
    def ok(self) -> bool:
        return self.status in LIVE_OK


def confirm_one(seq_id: str, offset: int, baseline: list[int],
                contributed: list[int], live: list[int] | None) -> LiveResult:
    """Classify the live OEIS data against baseline + what the gate computed."""
    if live is None:
        return LiveResult(seq_id, "UNREACHABLE", "could not fetch from OEIS")

    n = len(baseline)
    if live[:n] != baseline:
        if len(live) < n:
            return LiveResult(seq_id, "REVISED",
                              f"OEIS now publishes {len(live)} terms, fewer than the "
                              f"{n} in the frozen baseline", len(live))
        bad = next(i for i, (a, b) in enumerate(zip(live[:n], baseline, strict=True))
                   if a != b)
        return LiveResult(seq_id, "REVISED",
                          f"OEIS changed a({offset + bad}): baseline {baseline[bad]}, "
                          f"now {live[bad]}", len(live))

    extra = live[n:]
    if not extra:
        return LiveResult(seq_id, "PENDING",
                          "OEIS publishes only the baseline terms; nothing from here "
                          "is live yet", len(live))

    for i, (theirs, ours) in enumerate(zip(extra, contributed, strict=False)):
        if theirs != ours:
            return LiveResult(seq_id, "MISMATCH",
                              f"OEIS publishes a({offset + n + i}) = {theirs}, this "
                              f"repository computes {ours}", len(live), i)

    if len(extra) <= len(contributed):
        return LiveResult(seq_id, "CONFIRMED",
                          f"{len(extra)} of this repository's {len(contributed)} terms "
                          f"are published, all equal", len(live), len(extra))
    return LiveResult(seq_id, "AHEAD",
                      f"all {len(contributed)} of this repository's terms are published "
                      f"and equal; OEIS carries {len(extra) - len(contributed)} more "
                      f"past them", len(live), len(contributed))


def parse_bfile(text: str) -> list[tuple[int, int]]:
    """Read a b-file into its (n, a(n)) pairs, in file order.

    One "n a(n)" pair per line; blank lines and lines starting with # are
    skipped. Any other line is a ValueError naming it, not a skipped line: a
    reader that drops what it cannot parse reads a damaged b-file as a shorter,
    intact one.
    """
    pairs = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        try:
            if len(fields) != 2:
                raise ValueError
            pairs.append((int(fields[0]), int(fields[1])))
        except ValueError:
            raise ValueError(f"line {lineno} is not 'n a(n)': {line[:40]!r}") from None
    if not pairs:
        raise ValueError("no 'n a(n)' lines in it")
    return pairs


def confirm_bfile(seq_id: str, offset: int, baseline: list[int],
                  contributed: list[int], text: str | None) -> LiveResult:
    """confirm_one for the b-file, whose indices have to be right as well.

    The DATA field is a bare list, so a term in the wrong place there is simply
    a wrong term. A b-file states every index, and those can be wrong on their
    own: starting from a different offset than the one every a(n) here is
    numbered from, or skipping a line. Both are checked before the values are.
    """
    if text is None:
        return LiveResult(seq_id, "UNREACHABLE", "could not fetch the b-file from OEIS")
    try:
        pairs = parse_bfile(text)
    except ValueError as exc:
        return LiveResult(seq_id, "UNREACHABLE", f"could not read the b-file: {exc}")
    if pairs[0][0] != offset:
        return LiveResult(seq_id, "REVISED",
                          f"the OEIS b-file starts at a({pairs[0][0]}); the gate "
                          f"verified from a({offset})", len(pairs))
    for i, (n, _) in enumerate(pairs):
        if n != offset + i:
            # Inside the baseline this is the record the gate verified against
            # changing under it; past it, a term here with no row there.
            return LiveResult(seq_id, "REVISED" if i < len(baseline) else "MISMATCH",
                              f"the OEIS b-file goes from a({offset + i - 1}) to "
                              f"a({n})", len(pairs))
    return confirm_one(seq_id, offset, baseline, contributed, [v for _, v in pairs])


def _one_verdict(data: LiveResult, table: LiveResult) -> LiveResult:
    """Fold the DATA-field and b-file verdicts for one entry into one.

    Both have to pass. A failure of either is the verdict (the more serious one
    if both fail, with both reasons); otherwise the source carrying more of
    this repository's terms speaks for the entry, which for a long extension is
    the b-file.
    """
    data = dataclasses.replace(data, detail=f"DATA: {data.detail}")
    table = dataclasses.replace(table, detail=f"b-file: {table.detail}")
    bad = [x for x in (data, table) if not x.ok]
    if bad:
        worst = min(bad, key=lambda x: LIVE_SEVERITY.index(x.status))
        return dataclasses.replace(worst, detail="; ".join(x.detail for x in bad))
    return max((data, table), key=lambda x: (x.n_confirmed, x.n_live))


def confirm_live(results: list[Result], snapshot: dict, accepted: dict[str, int],
                 fetch=None, fetch_b=None) -> list[LiveResult]:
    """Check every sequence the offline gate passed against what the OEIS
    publishes: its DATA field (in the entry, from `fetch`) and, where somebody
    uploaded one, its b-file (from `fetch_b`).

    `accepted` says how many new terms of each sequence the OEIS has accepted.
    Fewer than that is not a wait for an editor, it is a loss: MISSING.

    A sequence that failed the gate is left out rather than reported as
    unconfirmed: its own failure is already the answer, and re-stating it as a
    second red line invites fixing the wrong thing.
    """
    fetch = fetch or fetch_entry
    fetch_b = fetch_b or fetch_bfile
    out = []
    for r in results:
        if not r.ok:
            continue
        baseline = list(snapshot.get(r.seq_id, {}).get("data") or [])
        ours = list(r.new_terms)
        verdict = _confirm_entry(r, baseline, ours, fetch(r.seq_id), fetch_b)
        due = accepted.get(r.seq_id, 0)
        if verdict.ok and verdict.n_confirmed < due:
            verdict = dataclasses.replace(
                verdict, status="MISSING",
                detail=f"the OEIS accepted {due} new terms, {verdict.n_confirmed} of them are "
                       f"confirmed now; {verdict.detail}")
        out.append(verdict)
    # Default-deny again: accepted terms that no module computes any more
    # cannot be confirmed, and saying nothing would look like a pass.
    for seq_id in sorted(set(accepted) - {r.seq_id for r in results}):
        out.append(LiveResult(seq_id, "MISSING", f"the OEIS accepted {accepted[seq_id]} new "
                                                 f"terms, and no module computes them"))
    return out


def confirm_export(now: datetime.datetime | None = None) -> LiveResult:
    """Is the export young enough to say what the OEIS publishes today?"""
    body = _get(f"{EXPORT}/time.txt", 60)
    if body is None:
        return LiveResult("export", "UNREACHABLE", "could not fetch its date")
    made = body.decode("utf-8", "replace").strip()
    try:
        age = (now or datetime.datetime.now(datetime.UTC)) - datetime.datetime.fromisoformat(made)
    except (ValueError, TypeError) as exc:             # TypeError: a time without a zone
        return LiveResult("export", "UNREACHABLE", f"could not read its date: {exc}")
    if abs(age) > EXPORT_MAX_AGE:                      # a date in the future would never expire
        return LiveResult("export", "STALE", f"made {made}, not within {EXPORT_MAX_AGE.days} days "
                                             f"of today: the entries can have changed since")
    return LiveResult("export", "CURRENT", f"made {made}")


def _confirm_entry(r: Result, baseline: list[int], ours: list[int], text: str | None,
                   fetch_b) -> LiveResult:
    if text is None:
        return LiveResult(r.seq_id, "UNREACHABLE", "could not fetch the entry")
    try:
        entry = parse_entry(r.seq_id, text)
    except ValueError as exc:
        return LiveResult(r.seq_id, "UNREACHABLE", f"could not read the entry: {exc}")
    if entry.offset != r.offset:
        return LiveResult(r.seq_id, "REVISED",
                          f"the OEIS entry starts at a({entry.offset}); the gate verified "
                          f"from a({r.offset})", len(entry.data))
    data = confirm_one(r.seq_id, r.offset, baseline, ours, entry.data)
    if not entry.has_bfile:
        return data
    return _one_verdict(data, confirm_bfile(r.seq_id, r.offset, baseline, ours, fetch_b(r.seq_id)))


def data_line(terms: list[int]) -> str:
    """The terms as the OEIS DATA field renders them."""
    return ", ".join(str(t) for t in terms)


def fits_in_data(terms: list[int]) -> bool:
    return len(data_line(terms)) <= DATA_CAP


def bfile_text(seq_id: str, offset: int, terms: list[int]) -> str:
    """Render a b-file: one "n a(n)" line per term, LF endings, no blank last line.

    The header comment is the form the OEIS itself generates. Note that this is
    rendered from the terms the gate just recomputed, never from a stored list:
    a b-file assembled by hand from an old run is exactly the transcription
    error `verify --live` exists to catch, and generating it from anything but
    the verified output would build that error in at the source.
    """
    last = offset + len(terms) - 1
    head = f"# {seq_id}: Table of n, a(n) for n = {offset}..{last}.\n"
    return head + "".join(f"{offset + i} {t}\n" for i, t in enumerate(terms))
