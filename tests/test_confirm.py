"""Tests for the confirmation check and the b-file renderer.

`verify` asks whether this repository is right. `verify --live` asks a question
that only exists now that the extensions were accepted: whether what the OEIS
publishes is what was computed here. The interesting cases are the ones where
the answer is no, because that is a wrong value in the OEIS under a human's
name, and because a check that cannot distinguish "not approved yet" from "the
published value disagrees with mine" would report both as drift and train its
reader to ignore it.
"""
from __future__ import annotations

import contextlib
import datetime
import http.server
import io
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oeisheadroom import verify  # noqa: E402
from oeisheadroom.verify import (  # noqa: E402
    Result,
    bfile_text,
    confirm_bfile,
    confirm_export,
    confirm_live,
    confirm_one,
    data_line,
    fetch_bfile,
    fetch_entry,
    fetch_published,
    fits_in_data,
    parse_bfile,
    parse_entry,
)

BASE = [1, 2, 3, 5, 8]
OURS = [13, 21, 34]
STORED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "A337114.seq")


def confirm(live, baseline=BASE, ours=OURS, offset=1):
    return confirm_one("A000001", offset, baseline, ours, live)


class TestConfirms(unittest.TestCase):
    def test_all_of_our_terms_published_and_equal_is_confirmed(self):
        r = confirm(BASE + OURS)
        self.assertEqual(r.status, "CONFIRMED")
        self.assertEqual(r.n_confirmed, 3)
        self.assertTrue(r.ok)

    def test_a_partially_approved_extension_confirms_what_is_there(self):
        """Editors approve in batches; two of three terms live is not a fault."""
        r = confirm(BASE + OURS[:2])
        self.assertEqual(r.status, "CONFIRMED")
        self.assertEqual(r.n_confirmed, 2)

    def test_terms_past_ours_are_reported_but_not_a_failure(self):
        r = confirm(BASE + OURS + [55, 89])
        self.assertEqual(r.status, "AHEAD")
        self.assertEqual(r.n_confirmed, 3)
        self.assertTrue(r.ok)
        self.assertIn("2 more", r.detail)

    def test_nothing_published_past_the_baseline_is_pending_not_drift(self):
        r = confirm(BASE)
        self.assertEqual(r.status, "PENDING")
        self.assertTrue(r.ok)


class TestRefuses(unittest.TestCase):
    def test_a_published_term_disagreeing_with_ours_is_a_mismatch(self):
        """The failure this check exists for: a wrong value live in the OEIS."""
        r = confirm(BASE + [13, 22, 34])
        self.assertEqual(r.status, "MISMATCH")
        self.assertFalse(r.ok)
        # baseline is a(1)..a(5); the second contributed term is a(7).
        self.assertIn("a(7)", r.detail)
        self.assertIn("22", r.detail)
        self.assertIn("21", r.detail)

    def test_the_mismatched_index_follows_the_offset(self):
        r = confirm(BASE + [13, 22, 34], offset=0)
        self.assertIn("a(6)", r.detail)

    def test_terms_past_ours_do_not_excuse_a_wrong_one_among_ours(self):
        """AHEAD is every one of our terms published and equal, then more. A
        live list longer than ours is still compared term by term where the two
        overlap, or a wrong value would pass as somebody extending further."""
        r = confirm(BASE + [13, 22, 34] + [55, 89])
        self.assertEqual(r.status, "MISMATCH")
        self.assertIn("a(7)", r.detail)

    def test_a_changed_baseline_term_is_revised_not_mismatch(self):
        """OEIS correcting data the gate verified against invalidates the gate."""
        r = confirm([1, 2, 4, 5, 8] + OURS)
        self.assertEqual(r.status, "REVISED")
        self.assertFalse(r.ok)
        self.assertIn("a(3)", r.detail)

    def test_a_shortened_entry_is_revised(self):
        r = confirm([1, 2, 3])
        self.assertEqual(r.status, "REVISED")
        self.assertFalse(r.ok)

    def test_unreachable_is_a_failure_not_a_skip(self):
        """Default-deny: not confirmed and cannot-check must not look alike."""
        r = confirm(None)
        self.assertEqual(r.status, "UNREACHABLE")
        self.assertFalse(r.ok)


def table(terms, offset=1, first_index=None):
    """A b-file somebody uploaded."""
    start = offset if first_index is None else first_index
    return "# A000001: Table of n, a(n) for n = 1..8.\n" + "".join(
        f"{start + i} {t}\n" for i, t in enumerate(terms))


def entry(terms, offset=1, bfile=False):
    """An entry as the official export stores it, with the terms on two lines."""
    head, tail = terms[:3], terms[3:]
    link = ('%H A000001 Somebody, <a href="/A000001/b000001.txt">Table of n, a(n)</a>\n'
            if bfile else "")
    return (f"%I A000001 #7 Sep 02 2026 14:50:50\n%S A000001 {','.join(map(str, head))},\n"
            f"%T A000001 {','.join(map(str, tail))}\n%N A000001 A test.\n{link}"
            f"%O A000001 {offset},2\n")


class TestParseBfile(unittest.TestCase):
    def test_reads_index_value_pairs_and_skips_comments_and_blanks(self):
        text = "# header\n\n1 1\n2 -3\r\n  3   123456789012345678901234567890  \n"
        self.assertEqual(parse_bfile(text),
                         [(1, 1), (2, -3), (3, 123456789012345678901234567890)])

    def test_layout_is_not_content(self):
        """Whitespace-only lines, indented comments, a comment holding numbers,
        tabs, CRLF and no final newline all read as the same pairs, and a value
        a thousand digits long is read exactly."""
        big = 10 ** 999 + 7
        want = [(1, 1), (2, 2), (3, big)]
        for text in (f"# A000001 (b-file synthesized from sequence entry)\n"
                     f"1 1\n2 2\n3 {big}\n",
                     f"\n   \n  # indented comment\n1\t1\n\t2  2 \n3 {big}",
                     f"1 1\r\n# 4 4\r\n\r\n2 2\r\n3 {big}\r\n"):
            with self.subTest(text=text[:24]):
                self.assertEqual(parse_bfile(text), want)

    def test_a_line_that_is_not_n_and_a_n_is_an_error_not_a_skip(self):
        """Skipping it would read a damaged b-file as a shorter, intact one."""
        for bad in ("1 1\n2 2 2\n", "1 1\n2 x\n", "<!DOCTYPE html>\n", "1 1\n2\n"):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                parse_bfile(bad)

    def test_a_b_file_with_no_terms_is_an_error(self):
        with self.assertRaises(ValueError):
            parse_bfile("# nothing here\n")


class TestConfirmBfile(unittest.TestCase):
    def check(self, text, offset=1):
        return confirm_bfile("A000001", offset, BASE, OURS, text)

    def test_a_b_file_carrying_all_our_terms_is_confirmed(self):
        r = self.check(table(BASE + OURS))
        self.assertEqual(r.status, "CONFIRMED")
        self.assertEqual(r.n_confirmed, 3)

    def test_a_b_file_pasted_a_line_off_is_a_mismatch(self):
        """The case the README names: every value one row early."""
        r = self.check(table(BASE + OURS[1:] + [55]))
        self.assertEqual(r.status, "MISMATCH")
        self.assertIn("a(6)", r.detail)

    def test_a_skipped_index_past_the_baseline_is_a_mismatch(self):
        text = table(BASE + OURS).replace("7 21\n", "")
        r = self.check(text)
        self.assertEqual(r.status, "MISMATCH")
        self.assertIn("a(8)", r.detail)

    def test_a_skipped_index_inside_the_baseline_is_revised(self):
        r = self.check(table(BASE + OURS).replace("3 3\n", ""))
        self.assertEqual(r.status, "REVISED")

    def test_a_gap_just_past_the_baseline_is_in_our_terms(self):
        """The baseline ends at a(5), so a missing a(6) is a term of ours
        with no row, not a change to what the gate verified against."""
        r = self.check(table(BASE + OURS).replace("6 13\n", ""))
        self.assertEqual(r.status, "MISMATCH")
        self.assertIn("a(5) to a(7)", r.detail)

    def test_a_repeated_row_is_not_an_extra_term(self):
        """A last row pasted twice would otherwise read as one term more than
        was computed here: AHEAD, a pass, for a damaged b-file."""
        r = self.check(table(BASE + OURS) + "8 34\n")
        self.assertEqual(r.status, "MISMATCH")
        self.assertIn("a(8)", r.detail)
        r = self.check(table(BASE + OURS).replace("3 3\n", "3 3\n3 3\n"))
        self.assertEqual(r.status, "REVISED")

    def test_a_changed_baseline_value_is_revised(self):
        r = self.check(table([1, 2, 4, 5, 8] + OURS))
        self.assertEqual(r.status, "REVISED")
        self.assertIn("a(3)", r.detail)

    def test_a_b_file_starting_at_another_offset_is_revised(self):
        """The DATA field carries no indices, so only the b-file can show that
        the OEIS moved the offset every a(n) here is numbered from."""
        r = self.check(table(BASE + OURS, first_index=0))
        self.assertEqual(r.status, "REVISED")
        self.assertIn("starts at a(0)", r.detail)

    def test_an_unreadable_b_file_is_not_confirmed(self):
        r = self.check("<html><body>Please try again later</body></html>\n")
        self.assertEqual(r.status, "UNREACHABLE")
        self.assertFalse(r.ok)

    def test_an_unfetchable_b_file_is_not_confirmed(self):
        r = self.check(None)
        self.assertEqual(r.status, "UNREACHABLE")
        self.assertFalse(r.ok)


class TestConfirmLive(unittest.TestCase):
    def snapshot(self):
        return {"A000001": {"data": BASE, "n_terms": len(BASE)}}

    def result(self, ok=True):
        return Result("A000001", ok, "reproduces every published term",
                      len(BASE), len(BASE) + len(OURS), list(OURS), 0.0, 1)

    def run_live(self, text, bfile=None, accepted=0):
        def fetch_b(sid):
            self.assertIn("/b000001.txt", text, "a b-file was fetched that nobody uploaded")
            return bfile

        return confirm_live([self.result()], self.snapshot(), {"A000001": accepted},
                            fetch=lambda sid: text, fetch_b=fetch_b)

    def test_classifies_the_entry_of_each_passing_sequence(self):
        for terms, status, confirmed in ((BASE + OURS, "CONFIRMED", 3),
                                         (BASE + OURS + [55], "AHEAD", 3),
                                         (BASE, "PENDING", 0),
                                         (BASE + [13, 21, 35], "MISMATCH", 2),
                                         (BASE[:4] + [9] + OURS, "REVISED", 0)):
            with self.subTest(status=status):
                out = self.run_live(entry(terms))
                self.assertEqual([(r.status, r.n_confirmed) for r in out], [(status, confirmed)])

    def test_a_value_pasted_in_twice_is_a_mismatch_not_an_extension(self):
        out = self.run_live(entry(BASE + [8] + OURS))
        self.assertEqual(out[0].status, "MISMATCH")
        self.assertIn("a(6)", out[0].detail)

    def test_an_entry_with_another_offset_is_revised(self):
        """The terms are equal and every one of them now has another index."""
        out = self.run_live(entry(BASE + OURS, offset=0))
        self.assertEqual(out[0].status, "REVISED")
        self.assertIn("a(0)", out[0].detail)

    def test_fewer_terms_than_were_accepted_is_missing(self):
        """An editor who takes accepted terms out again leaves an entry that
        looks as if they had never been approved."""
        for terms in (BASE, BASE + OURS[:2]):
            with self.subTest(terms=terms):
                self.assertTrue(self.run_live(entry(terms))[0].ok)
                out = self.run_live(entry(terms), accepted=3)
                self.assertEqual(out[0].status, "MISSING")
                self.assertFalse(out[0].ok)
                self.assertIn("accepted 3 new terms", out[0].detail)
        self.assertEqual(self.run_live(entry(BASE + OURS), accepted=3)[0].status, "CONFIRMED")
        self.assertEqual(self.run_live(entry(BASE + OURS + [55]), accepted=3)[0].status, "AHEAD")

    def test_missing_does_not_hide_a_wrong_term(self):
        out = self.run_live(entry(BASE + [13, 22]), accepted=3)
        self.assertEqual(out[0].status, "MISMATCH")

    def test_accepted_terms_that_no_module_computes_are_missing(self):
        out = confirm_live([], {}, {"A000001": 3}, fetch=None, fetch_b=None)
        self.assertEqual([r.status for r in out], ["MISSING"])

    def test_a_wrong_term_past_the_data_field_is_caught_in_the_b_file(self):
        """An extension too long for DATA is published in its b-file, so a
        check reading DATA alone confirms the head and never sees the rest."""
        out = self.run_live(entry(BASE + OURS[:1], bfile=True), table(BASE + [13, 21, 35]))
        self.assertEqual(out[0].status, "MISMATCH")
        self.assertIn("b-file", out[0].detail)
        self.assertIn("a(8)", out[0].detail)

    def test_the_b_file_speaks_for_terms_the_data_field_was_trimmed_of(self):
        out = self.run_live(entry(BASE + OURS[:1], bfile=True), table(BASE + OURS), accepted=3)
        self.assertEqual(out[0].status, "CONFIRMED")
        self.assertEqual(out[0].n_confirmed, 3)

    def test_a_wrong_data_field_is_not_rescued_by_a_right_b_file(self):
        out = self.run_live(entry(BASE + [13, 22], bfile=True), table(BASE + OURS))
        self.assertEqual(out[0].status, "MISMATCH")
        self.assertIn("DATA", out[0].detail)

    def test_an_unfetchable_b_file_is_not_confirmed_by_the_data_field(self):
        """Default-deny: half the published record checked is not a pass."""
        out = self.run_live(entry(BASE + OURS, bfile=True), None)
        self.assertEqual(out[0].status, "UNREACHABLE")

    def test_a_mismatch_outranks_an_unreachable_source(self):
        out = self.run_live(entry(BASE + [13, 21, 35], bfile=True), None)
        self.assertEqual(out[0].status, "MISMATCH")

    def test_when_both_fail_both_reasons_are_given(self):
        out = self.run_live(entry(BASE[:4] + [9], bfile=True), "<html>challenge</html>\n")
        self.assertEqual(out[0].status, "REVISED")
        self.assertIn("DATA: OEIS changed", out[0].detail)
        self.assertIn("b-file: could not read", out[0].detail)

    def test_an_entry_that_cannot_be_had_or_read_is_unreachable(self):
        whole = entry(BASE + OURS)
        for text in (None, "", "404: Not Found", whole.replace("A000001", "A000002"),
                     whole[:whole.index("%T")], whole.replace("%O A000001 1,2\n", ""),
                     "".join(line for line in whole.splitlines(True) if line[:2] != "%T")):
            with self.subTest(text=text):
                self.assertEqual(self.run_live(text, accepted=3)[0].status, "UNREACHABLE")

    def test_a_sequence_that_failed_the_gate_is_not_reported_twice(self):
        calls = []
        out = confirm_live([self.result(ok=False)], self.snapshot(), {"A000001": 3},
                           fetch=calls.append, fetch_b=calls.append)
        self.assertEqual(out, [])
        self.assertEqual(calls, [])           # and it does not hit the network


@contextlib.contextmanager
def served(body: bytes, returncode: int = 0, stderr: bytes = b"", log=None):
    """Stand in for curl: every fetch returns this body, exit status and stderr.
    What the fetch reports on stderr goes to `log` (a StringIO), or nowhere."""
    done = subprocess.CompletedProcess([], returncode, stdout=body, stderr=stderr)
    with mock.patch.object(verify.subprocess, "run", return_value=done) as run, \
            contextlib.redirect_stderr(log if log is not None else io.StringIO()):
        yield run


class TestExport(unittest.TestCase):
    """robots.txt of oeis.org keeps programs out of its search; the export does not."""

    def test_asks_the_official_export_and_says_who_asks(self):
        with served(b"%I A337114\n") as run:
            self.assertEqual(fetch_entry("A337114"), "%I A337114\n")
        command = run.call_args.args[0]
        self.assertEqual(command[-1], "https://raw.githubusercontent.com/oeis/oeisdata/main/"
                                      "seq/A337/A337114.seq")
        self.assertRegex(command[command.index("-A") + 1], r"^oeisheadroom/[\d.]+$")

    def test_no_program_here_uses_the_search_or_calls_itself_a_browser(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        programs = [path for pattern in ("*.py", "oeisheadroom/*", "second/*", "sequences/*",
                                         ".github/workflows/*")
                    for path in root.glob(pattern) if path.is_file()]
        self.assertGreater(len(programs), 13)
        for path in programs:
            source = path.read_bytes()
            for forbidden in (b"oeis.org/search", b"oeis.org/draft", b"oeis.org/edit",
                              b"oeis.org/history", b"Mozilla"):
                self.assertFalse(forbidden in source, f"{path.name}: {forbidden}")

    def test_an_export_that_stands_still_does_not_count_as_today(self):
        """Terms that were taken out are still in an old export."""
        made = "2026-05-27T03:00:21-04:00"          # 07:00:21 UTC
        for now, status in (("2026-05-27T07:05:00", "CURRENT"),
                            ("2026-06-01T14:26:00", "CURRENT"),    # it stood still for 127 hours
                            ("2026-06-03T07:00:21", "CURRENT"),
                            ("2026-06-03T07:00:22", "STALE"),
                            ("2026-10-01T00:00:00", "STALE"),
                            ("2026-05-20T07:00:20", "STALE")):     # from the future
            with self.subTest(now=now), served(made.encode() + b"\n") as run:
                got = confirm_export(datetime.datetime.fromisoformat(now + "+00:00"))
                self.assertEqual(got.status, status)
                self.assertEqual(got.ok, status == "CURRENT")
                self.assertIn(made, got.detail)
                self.assertEqual(run.call_args.args[0][-1], "https://raw.githubusercontent.com/"
                                                            "oeis/oeisdata/main/time.txt")

    def test_an_export_without_a_readable_date_is_not_current(self):
        for body, returncode in ((b"", 0), (b"<html>", 0), (b"2026-05-27T03:00:21\n", 0),
                                 (b"", 22)):
            with self.subTest(body=body), served(body, returncode):
                self.assertEqual(confirm_export().status, "UNREACHABLE")

    def test_reads_a_stored_entry(self):
        with open(STORED, encoding="utf-8") as fh:
            stored = parse_entry("A337114", fh.read())
        self.assertEqual((stored.offset, len(stored.data), stored.has_bfile), (1, 36, False))
        self.assertEqual(stored.data[21:25], [773, 912, 1237, 1430])   # over the line breaks
        self.assertEqual(stored.data[-1], 14280)

    def test_an_uploaded_b_file_is_noticed(self):
        self.assertTrue(parse_entry("A000001", entry(BASE, bfile=True)).has_bfile)
        self.assertFalse(parse_entry("A000001", entry(BASE)).has_bfile)

    def test_the_snapshot_reads_the_data_field(self):
        with served(entry(BASE).encode()):
            self.assertEqual(fetch_published("A000001"), BASE)

    def test_a_failed_fetch_is_none_and_says_why(self):
        """UNREACHABLE alone does not say whether to retry or change something.
        The reason goes to stderr, and so into the CI log."""
        log = io.StringIO()
        with served(entry(BASE).encode(), returncode=22, log=log,
                    stderr=b"curl: (22) The requested URL returned error: 404"):
            self.assertIsNone(fetch_published("A000001"))
        self.assertIn("A000001.seq", log.getvalue())
        self.assertIn("error: 404", log.getvalue())

    def test_a_page_that_is_no_entry_is_none_and_is_quoted(self):
        log = io.StringIO()
        with served(b"<html>Too Many Requests</html>", log=log):
            self.assertIsNone(fetch_published("A000001"))
        self.assertIn("Too Many Requests", log.getvalue())


class TestFetchBfile(unittest.TestCase):
    def setUp(self):
        sleep = mock.patch.object(verify.time, "sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def test_asks_for_the_entry_s_own_b_file_ten_seconds_after_the_last(self):
        with served(b"1 1\n") as run:
            self.assertEqual(fetch_bfile("A319381"), "1 1\n")
        self.assertIn("https://oeis.org/A319381/b319381.txt", run.call_args.args[0])
        self.sleep.assert_called_once_with(10)

    def test_an_http_error_is_none_rather_than_the_error_page(self):
        with served(b"<html>404</html>", returncode=22):
            self.assertIsNone(fetch_bfile("A000001"))

    def test_a_byte_order_mark_is_not_part_of_the_first_line(self):
        with served(b"\xef\xbb\xbf1 1\n"):
            self.assertEqual(fetch_bfile("A000001"), "1 1\n")


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/moved":
            self.send_response(302)
            self.send_header("Location", "/b000001.txt")
            self.end_headers()
        elif self.path == "/b000001.txt":
            body = b"1 1\n"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


class TestGetOverHttp(unittest.TestCase):
    """The fetch through a real curl and a local server, since the flags are
    the behaviour: an error status must be a failed fetch, not an error page
    handed on as content, and a redirect must be followed."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("curl"):
            raise unittest.SkipTest("curl is not installed")
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.no_proxy = mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"})
        cls.no_proxy.start()

    @classmethod
    def tearDownClass(cls):
        cls.no_proxy.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def test_the_body_is_returned(self):
        self.assertEqual(verify._get(self.base + "/b000001.txt", 10), b"1 1\n")

    def test_a_redirect_is_followed(self):
        self.assertEqual(verify._get(self.base + "/moved", 10), b"1 1\n")

    def test_an_error_status_is_none_and_says_which(self):
        log = io.StringIO()
        with contextlib.redirect_stderr(log):
            self.assertIsNone(verify._get(self.base + "/missing", 10))
        self.assertIn("404", log.getvalue())


class TestBfile(unittest.TestCase):
    def test_lines_are_index_and_value_from_the_offset(self):
        text = bfile_text("A000001", 1, [1, 2, 3])
        self.assertEqual(text.splitlines()[1:], ["1 1", "2 2", "3 3"])

    def test_the_header_names_the_range_the_file_actually_covers(self):
        self.assertTrue(bfile_text("A000001", 0, [1, 2, 3]).startswith(
            "# A000001: Table of n, a(n) for n = 0..2.\n"))

    def test_an_offset_of_zero_starts_at_zero(self):
        self.assertEqual(bfile_text("A000001", 0, [7]).splitlines()[1], "0 7")

    def test_data_line_matches_the_oeis_rendering(self):
        self.assertEqual(data_line([1, 2, 3]), "1, 2, 3")

    def test_a_long_extension_is_flagged_as_needing_a_bfile(self):
        self.assertFalse(fits_in_data(list(range(1000, 1100))))

    def test_a_short_one_is_not(self):
        self.assertTrue(fits_in_data([1, 2, 3]))

    def test_the_cap_itself_still_fits(self):
        self.assertTrue(fits_in_data([10 ** (verify.DATA_CAP - 1)]))
        self.assertFalse(fits_in_data([10 ** verify.DATA_CAP]))


if __name__ == "__main__":
    unittest.main()
