# Principles
Checked: 2026-12-31

One page for the next person who changes this code, and for anyone asked to explain it.

## Product principles
- It finds counting sequences in the OEIS that stopped early for want of patience, and computes further terms of seven.
- `oeisheadroom verify` recomputes all 153 terms that the OEIS had published before this project, then 123 new ones. It
  works offline and takes about a minute. If one published term of a sequence differs, none of its new terms counts.
- No new term is read from a stored list. The README tables are written by the same run.
- It proves nothing. A new term is what a program says that agreed with the OEIS wherever the OEIS had spoken.
- All 123 new terms are counted a second time by another method: 98 by a plain program in C, one object at a time, and
  the 25 of A337114 and A347414 with a power series that counts the trees of every partition.
- It does not send anything to the OEIS. `bfile` writes a file, and a person decides what to do with it.

## Design principles
- What cannot be checked has failed: a module that does not load, a sequence without a saved baseline, a baseline without
  a module, `oeisheadroom/verify.py` (`check_one`, `check_all`).
- The baseline `published.json` is from 30 August 2026, before the new terms were in the OEIS, and stays so. Today's
  OEIS holds our own numbers and can no longer judge them.
- "Is this code right" and "does the OEIS show what we computed" are two questions. The first runs on every push, the
  second needs the network and runs every Monday, `.github/workflows/ci.yml`.
- Each way in which the OEIS can differ has its own name (`MISSING`, `MISMATCH`, `REVISED`, `UNREACHABLE`),
  `confirm_live` in `oeisheadroom/verify.py`.
- A survey is made from one commit of the official export of the OEIS and names it, so that the same command gives the same
  file, `oeisheadroom/survey.py`.
- Programs keep to the rules of the OEIS: they read its official export (github.com/oeis/oeisdata, about a day behind the
  website), say who they are, never touch the search, and wait ten seconds before each file from oeis.org,
  `tests/test_confirm.py::test_no_program_here_uses_the_search_or_calls_itself_a_browser`.
- One file per sequence, standard library only, with the definition and the reason for the shortcut at its top,
  `sequences/a319381.py`.
- The second program may be slow but not clever: no merged states, no symmetry, no packed numbers,
  `second/plain_count.c`. Where listing is out of reach it may be clever in another way than the first, and then its sums
  over everything have to be numbers that others know, `second/orbit_series.py`.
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
| A mistake begins only at sizes that neither the baseline nor the small counts reach. With 20 bits per number in place of 32, A319381 gives a wrong a(49) and a(50), and the gate stays green | For five sequences a second program that lists every object, run to the same length in CI and compared term by term | `.github/workflows/ci.yml::Every new term, a second time`, `tests/test_second_program.py::test_a_wrong_a_missing_and_an_extra_term_are_named` |
| The same for A337114 and A347414, 25 terms. With at most 24 equal branches at a vertex, A337114 gives 1909 in place of 1910 for a(26), and the gate stays green | A second program that counts the trees of every partition with a power series. Its counts equal those of all real trees with up to 9 vertices, partition by partition, and add up to A000055 and A000081 | `.github/workflows/ci.yml::Every new term, a second time`, `tests/test_sequence_logic.py::test_the_power_series_counts_the_trees_of_every_single_partition` |
| Both programs for A337114 and A347414 rest on the same known fact, that k equal branches can be exchanged and make every orbit k times as large | The orbits of all real trees and forests with up to 8 vertices are found without it, by rooting each tree at every vertex and by marking each vertex of a forest: two vertices belong together exactly when the results are equal. Seen red with the same wrong rule in both programs | `tests/test_sequence_logic.py::test_orbit_partition_algorithms_against_actual_small_forests_and_trees` |
| A module reaches less far than before, or a new term changes, and the gate still passes | CI writes the README again from the run and compares. Seen red with one term less | `.github/workflows/ci.yml::README is what the verifier prints` |
| The OEIS shows another number than ours, or ours one line off | The DATA field is compared with its offset, and an uploaded b-file with its indices. Seen red with the comparison switched off | `tests/test_confirm.py::test_a_b_file_pasted_a_line_off_is_a_mismatch`, `tests/test_cli_integrity.py::test_live_cli_failure_changes_exit_status` |
| The OEIS takes our terms out again, all or some | `accepted.json` holds the 123 accepted terms, and fewer confirmed ones are `MISSING` and turn the Monday run red | `tests/test_confirm.py::test_fewer_terms_than_were_accepted_is_missing`, `tests/test_cli_integrity.py::test_the_accepted_terms_are_the_new_terms_of_the_readme` |
| The export stands still, so the Monday run goes on confirming terms that the OEIS has changed or taken out. It has stood still for 133 hours, the longest gap in 1,378 commits | Its own date, `time.txt`, is read in the same run: more than 7 days old is `STALE`, no readable date is `UNREACHABLE`, both red. `snapshot` reads it too and writes nothing. Up to that age a change can stay unseen until the next Monday | `tests/test_confirm.py::test_an_export_that_stands_still_does_not_count_as_today`, `tests/test_cli_integrity.py::test_live_cli_fails_on_an_old_export_though_every_term_is_in_it`, `tests/test_cli_integrity.py::test_a_snapshot_of_an_old_export_is_refused` |
| The baseline is replaced by today's OEIS, so that the gate checks our numbers against themselves | `snapshot` refuses under whatever name the file is given, and a test holds the SHA-256 of the 153 terms | `tests/test_cli_integrity.py::test_the_frozen_baseline_is_refused_under_any_name`, `tests/test_second_program.py::test_the_baseline_is_still_the_one_of_30_august` |
| A list from the survey cannot be traced to what it was made from. This was so for the 1,765 sequences of 30 August 2026, made from two files on oeis.org that change daily | The list names the commit of the export that gives it again, and the Monday run does so and compares the bytes. The total noted at first, 399,277, is 493 more than the entries in the commit: most likely numbers reserved for an author without any terms yet. That is not shown, and the README says so | `.github/workflows/ci.yml::The survey, made again from its commit`, `tests/test_survey_boundaries.py::test_the_list_of_august_is_unchanged_and_names_its_commit` |
| A download is cut off and the survey is shorter without a word | An archive without its last file, `time.txt`, is refused, and nothing is written | `tests/test_survey_boundaries.py::test_an_archive_cut_off_anywhere_is_no_survey` |
