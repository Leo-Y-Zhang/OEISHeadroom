# Principles
Checked: 2026-12-31

One page for the next person who changes this code, and for anyone asked to explain it.

## Product principles
- It finds counting sequences in the OEIS that stopped early for want of patience, and computes further terms of seven.
- `oeisheadroom verify` recomputes all 153 terms that the OEIS had published before this project, then 123 new ones. It
  works offline and takes about a minute. If one published term of a sequence differs, none of its new terms counts.
- No new term is read from a stored list. The README tables are written by the same run.
- It proves nothing. A new term is what a program says that agreed with the OEIS wherever the OEIS had spoken.
- 98 of the 123 new terms are counted a second time by a plain program in C, one object at a time. The other 25, of
  A337114 and A347414, rest on one program each.
- It does not send anything to the OEIS. `bfile` writes a file, and a person decides what to do with it.

## Design principles
- What cannot be checked has failed: a module that does not load, a sequence without a saved baseline, a baseline without
  a module, `oeisheadroom/verify.py` (`check_one`, `check_all`).
- The baseline `published.json` is from 30 August 2026, before the new terms were in the OEIS, and stays so. Today's
  OEIS holds our own numbers and can no longer judge them.
- "Is this code right" and "does the OEIS show what we computed" are two questions. The first runs on every push, the
  second needs the network and runs every Monday, `.github/workflows/ci.yml`.
- Each way in which the OEIS can differ has its own name (`MISMATCH`, `REVISED`, `UNREACHABLE`), `confirm_one` in
  `oeisheadroom/verify.py`.
- One file per sequence, standard library only, with the definition and the reason for the shortcut at its top,
  `sequences/a319381.py`.
- The second program may be slow but not clever: no merged states, no symmetry, no packed numbers,
  `second/plain_count.c`.
- When a worker process fails, all its work is thrown away and counted again in one process, never added up without the
  missing part, `sequences/a325556.py`.

## Threat model
Worth protecting: 123 numbers that stand in the OEIS under a person's name. A wrong one looks like a right one, and other
people build on it. Nobody attacks this; the danger is our own mistake. Left out on purpose: a proof of any term, and
guarding against a module that wants to do harm, because `verify` runs the modules.

| What could go wrong | What stops it | Proof |
| :-- | :-- | :-- |
| An algorithm is wrong for a published term, and the list in its module is edited until the two agree | The list has to equal `published.json` first, then the computed terms have to equal the list. Seen red with either comparison switched off | `tests/test_verify.py::test_editing_published_to_match_a_wrong_output_still_fails`, `tests/test_verify.py::test_one_wrong_term_fails_and_names_the_index` |
| All published terms are right and the last new one is wrong, because the last term has a rule of its own (A319381). The gate stays green: tried, exit 0 | Every small length is compared with a plain count of all plane trees. Seen red with that rule broken | `tests/test_sequence_logic.py::test_plane_tree_chain_condition_against_all_ordered_trees` |
| A mistake begins only at sizes that neither the baseline nor the small counts reach. With 20 bits per number in place of 32, A319381 gives a wrong a(49) and a(50), and the gate stays green | For five sequences a second program that lists every object, run to the same length in CI and compared term by term | `.github/workflows/ci.yml::Every object, one at a time`, `tests/test_second_program.py::test_a_wrong_a_missing_and_an_extra_term_are_named` |
| The same for A337114 and A347414, 25 terms | Nothing for a new term | OPEN: a second program with another method for these two |
| A module reaches less far than before, or a new term changes, and the gate still passes | CI writes the README again from the run and compares. Seen red with one term less | `.github/workflows/ci.yml::README is what the verifier prints` |
| The OEIS shows another number than ours, or ours one line off | The b-file is compared with its indices, the DATA field as well. Seen red with the comparison switched off | `tests/test_confirm.py::test_a_b_file_pasted_a_line_off_is_a_mismatch`, `tests/test_cli_integrity.py::test_live_cli_failure_changes_exit_status` |
| The OEIS takes our terms out again, all or some. The Monday run says `PENDING` or `CONFIRMED` and stays green, although all 123 were accepted | Only the number in its log, which nobody has to read | OPEN: let `verify --live` fail when fewer terms are confirmed than were accepted |
| The baseline is replaced by today's OEIS, so that the gate checks our numbers against themselves | `snapshot` refuses under whatever name the file is given, and a test holds the SHA-256 of the 153 terms | `tests/test_cli_integrity.py::test_the_frozen_baseline_is_refused_under_any_name`, `tests/test_second_program.py::test_the_baseline_is_still_the_one_of_30_august` |
| The list of 1,765 sequences cannot be made again: `survey.json` has no date and the OEIS files behind it are not kept; the totals 26,751 and 399,277 in the README are typed by hand | Nothing | OPEN: store the date and the SHA-256 of both files with the survey, and fill the totals from it |
