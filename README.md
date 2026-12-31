# OEISHeadroom

Find the OEIS sequences that stopped early because somebody's brute force ran
out of patience, then finish the job.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/oeisheadroom-dark.svg">
  <img alt="Seven rows of squares: hollow for each sequence's published terms, filled for the new ones" src="docs/media/oeisheadroom-light.svg" width="100%">
</picture>

The OEIS marks sequences whose author wants more terms with the keyword `more`.
There were 26,751 of them on 2026-08-30, and almost none are attackable: probable-prime
searches are a specialist sport, and the famous short sequences are short
because supercomputers have already failed at them. This finds the residue --
**1,765 counting sequences** whose published data stops at a value small
enough that the wall was patience, not difficulty -- and then attacks some.

## Results

**7 of 7 implementations reproduce every term the OEIS
publishes** (153 published values recomputed from scratch).
7 sequences were extended, by **123 new terms** in total.

| sequence | published | new | total | what it counts |
|---|---:|---:|---:|---|
| [A319381](https://oeis.org/A319381) | 22 | **+28** | 50 | Number of plane trees with n nodes where the sequence of branches directly... |
| [A323586](https://oeis.org/A323586) | 14 | **+27** | 41 | Number of plane partitions of n with no repeated rows (or, equivalently, n... |
| [A325556](https://oeis.org/A325556) | 25 | **+17** | 42 | Number of necklace compositions of n with distinct circular differences up... |
| [A325555](https://oeis.org/A325555) | 25 | **+16** | 41 | Number of necklace compositions of n with distinct differences up to sign. |
| [A347414](https://oeis.org/A347414) | 25 | **+13** | 38 | Number of partitions of n which occur as the automorphism orbit sizes of a... |
| [A337114](https://oeis.org/A337114) | 24 | **+12** | 36 | Number of distinct node-partitions of n-vertex trees. |
| [A353403](https://oeis.org/A353403) | 18 | **+10** | 28 | Number of compositions of n whose own reversed run-lengths are a subsequen... |

The `published` column is the OEIS data as of 2026-08-30, before any of
this was submitted, and it stays there. All 123 new terms have since
been accepted into the OEIS, so re-snapshotting now would quietly fold this
repository's own output into the data it is checked against -- 153
independent values would become 153 plus 123 of
its own, and the gate would be grading its own homework while still printing a
pass. The baseline is frozen and `snapshot` refuses to overwrite it without
`--force`.

### The new terms

**A319381** -- a(23)..a(50):

```
1390, 1873, 2494, 3323, 4376, 5830, 7655, 10091, 13281, 17363, 22633, 29610, 38419, 50029, 64812, 84032, 108529, 140325, 180808, 233007, 299489, 384898, 493435, 633090, 810069, 1036427, 1324168, 1690879
```

**A323586** -- a(14)..a(40):

```
1939, 3127, 4964, 7844, 12331, 19192, 29747, 45837, 70177, 106882, 162065, 244407, 366991, 548722, 816954, 1211346, 1789655, 2633781, 3862730, 5645935, 8224867, 11944079, 17292764, 24961488, 35928736, 51572110, 73827039
```

**A325555** -- a(26)..a(41):

```
6066, 8347, 11522, 15432, 21094, 28448, 38750, 52060, 70635, 93595, 127353, 169419, 227569, 301797, 406086, 537445
```

**A325556** -- a(26)..a(42):

```
2479, 3483, 4675, 6321, 8613, 11667, 15769, 21521, 28719, 38181, 51655, 67783, 90825, 119529, 158677, 206837, 273913
```

**A337114** -- a(25)..a(36):

```
1430, 1910, 2229, 2913, 3397, 4431, 5092, 6619, 7651, 9727, 11311, 14280
```

**A347414** -- a(26)..a(38):

```
2231, 2821, 3399, 4308, 5096, 6457, 7654, 9516, 11313, 14004, 16444, 20411, 23931
```

**A353403** -- a(18)..a(27):

```
4588, 8270, 14381, 25491, 45054, 79902, 141055, 249741, 442169, 783293
```


## Why you should believe any of this

You shouldn't, on my say-so. Run it:

```
pip install -e .
oeisheadroom verify          # recompute every published term, then go past them
oeisheadroom verify --live   # and check the OEIS publishes what was computed
oeisheadroom bfile           # render b-files for uploading, from verified terms
```

The argument is narrow and mechanical. **An extension is worth nothing unless
the same program also reproduces every term the OEIS already publishes.**
Agreeing with twenty-five published values by accident is not possible, so exact
agreement is evidence the definition was understood, and disagreement on one
value is proof it was not. `verify` does that first and refuses to report
anything past the published data until it passes.

Three properties of the gate are deliberate:

- **Default-deny.** A module that fails to import, whose `terms()` raises, or
  that has no snapshot is a FAILURE, never a skip, and so is a sequence in the
  snapshot with no module. An unrunnable check and a passing check must not look
  alike.
- **The published data is snapshotted independently.** A wrong implementation
  can be made self-consistent by quietly editing its own idea of what OEIS says.
  `published.json` is fetched from OEIS and committed, and the module is checked
  against *it*, not against itself. There is a test for exactly this attack.
- **CI proves the gate goes red.** It corrupts one computed term and requires
  the same command to reject it. A gate never observed failing is decoration.

## The second program

Agreement with the published terms says little about a mistake that begins further out. So
all seven sequences are counted twice, by programs that share no code and no shortcut with
the ones in `sequences/`, which merge states, use symmetries and pack numbers.

For five of them, [`second/plain_count.c`](second/plain_count.c) lists the objects one at a
time: it builds each composition, plane partition or tree from the definition and adds one.

A337114 and A347414 ask which partitions are the orbit sizes of a tree or of a forest, and
listing every tree with 36 vertices is out of reach. The first programs build the set of
these partitions. [`second/orbit_series.py`](second/orbit_series.py) never does: with a power
series it works out exactly how many trees have each partition, and counts the partitions
where that number is not zero. Added up over all partitions, its numbers have to be the
known numbers of trees, 6,226,306,037,178 for 36 vertices.

```
cc -O2 -o plain_count second/plain_count.c
python second/compare.py ./plain_count
```

All 123 new terms come out the same, 98 of them one at a time and 25 with the
power series, in half a minute on a GitHub runner. CI runs it on every push.

## Confirming the published record

The gate asks whether this repository is right. Since the extensions were
accepted there is a second question it cannot answer from the inside: whether
what the OEIS publishes is what was computed. An editor trimming a term, a
b-file pasted a line off, a submission assembled from an older run -- each puts
a wrong value into the OEIS under a human author's name, and leaves this
repository passing its own gate.

`oeisheadroom verify --live` reads each entry and compares its offset and its
DATA field against the frozen baseline plus the terms the gate just recomputed.
It does not ask the website, whose robots.txt keeps programs out of its search.
It reads the official export of the OEIS on GitHub,
[oeis/oeisdata](https://github.com/oeis/oeisdata), which is pushed about once a
day: **a change on the website can take a day to show here.** The export has
stood still for longer: 133 hours is the longest gap in its 1,378 commits from
February 2023 to December 2026. An old export still shows terms that the OEIS
has taken out, so its date is read as well, and **the run fails when it is more
than seven days old**: room for such a pause, and the time between two runs.

If somebody uploaded a b-file (none of the seven has one today), that is fetched
as well and both have to pass, because an extension longer than the DATA field is
published there, and because a b-file states its indices, which can be wrong on
their own.

[`accepted.json`](accepted.json) says how many new terms of each sequence the
OEIS has accepted, all 123. When fewer are confirmed, the run fails: an entry
that lost its new terms looks exactly like one that never got them.

Every way this can disagree gets its own verdict, because a check that reports
"not approved yet" and "the published value disagrees with mine" as the same
yellow warning trains its reader to ignore both:

| verdict | meaning |
|---|---|
| `CONFIRMED` | OEIS carries some or all of these terms, every one equal |
| `AHEAD` | all of them, and more past them: somebody extended further |
| `PENDING` | still only the baseline, nothing from here is live yet |
| `MISSING` | fewer of these terms are confirmed than the OEIS accepted |
| `MISMATCH` | OEIS and this repository disagree on a term past the baseline |
| `REVISED` | OEIS changed a term, or the offset, the gate verified against |
| `UNREACHABLE` | could not fetch or read -- not confirmed, which is not a pass |
| `STALE` | the export itself is too old to say what the OEIS publishes today |

The first three are fine; the last five exit non-zero. CI runs this weekly
rather than on every push: wiring a network check into the gate is how a gate
stops running the day the network does.

`oeisheadroom bfile` renders the OEIS b-file for each sequence -- `n a(n)` per
line -- from the terms the gate just recomputed, never from a stored list, since
a b-file typed up from an old run is exactly the transcription error above. It
also reports which extensions overflow the DATA field (about 260 characters) and
therefore need a b-file rather than merely allowing one.

## Finding the sequences

```
oeisheadroom survey
```

Two things had to be got right here, and both were got wrong first. They are
worth recording because each produced a confident, useless answer.

**The search API cannot do this.** It caps pagination at `start=200`, so it will
not enumerate a 19,113-result query however politely you ask. The official export
carries every entry, and a commit of it names the same entries for good. So a
survey is made from one commit and stores its name. For `survey.json` that is
[the commit of 2026-08-30](https://github.com/oeis/oeisdata/commit/5fa297149d8e7f69eb20a8d6ab59f0386ad375c3)
with 398,784 entries, and anybody can make the file again from it, equal
to the byte (about 200 MB, one to two minutes):

```
oeisheadroom survey --commit 5fa297149d8e7f69eb20a8d6ab59f0386ad375c3
```

CI does that every Monday. The list was first committed on that day, made from
two files on oeis.org that change daily and were not kept. The commit gives the
same 1,765 sequences. Only the total noted then is another one: 399,277,
which is 493 more. One of the two files also lists numbers that are reserved for
an author and have no terms yet. On 30 December 2026 it had 643 names more than
the export of that day, all of this kind. That is most likely the difference in
August as well, but it is not shown.

**Few terms means HARD, not neglected -- unless the terms are also small.** The
first filter keyed on term count alone and returned Dedekind numbers, posets and
polycubes: every one famous, every one hopeless, all short because the answers
explode. What separates neglect from difficulty is *the magnitude of the last
published term*. A counting sequence that stops after twelve terms at a value of
forty thousand did not stop because the answer got big.

**And that inference only holds if the sequence grows.** Counts of maximum-size
objects oscillate violently -- A375299, longest winning paths in n X n Hex, runs
`... 1298, 83648, 16631833, 70630` -- so the last term there measures nothing at
all. That was checked against the authoritative `%S`/`%T` lines before the
filter was changed: the data is real, the assumption was wrong. Monotonicity is
a criterion, not a preference. Both mistakes have tests named after them.

## What this does not claim

**This repository is not the OEIS.** The terms are computed, verified against
the published data, and published here for anyone to check. Submitting them was
a separate act by a human author: all seven extensions were submitted and
reviewed by OEIS editors, and all seven are now published there (the last,
A337114 a(25)-a(36), on 2 September 2026). The OEIS entries are the record;
this repository is the evidence behind them.

A verified extension is a claim about *a program agreeing with the OEIS on every
value the OEIS states, and continuing*. It is not a proof. For all 123
terms a second, independent program agrees; two programs can still share a
misreading of the definition.

Where an implementation failed to reproduce the published terms, that is
reported as a failure in the table above rather than removed. A repository whose
premise is that green results need checking should show its own red ones.

## Layout

| path | purpose |
|---|---|
| `oeisheadroom/survey.py` | the filter over every entry of the OEIS |
| `oeisheadroom/verify.py` | the gate: reproduce, then extend |
| `oeisheadroom/__main__.py` | CLI |
| `sequences/aNNNNNN.py` | one independent implementation per sequence |
| `second/` | a second program for every sequence, and the comparison |
| `published.json` | what OEIS published, with the date it was fetched |
| `accepted.json` | how many new terms the OEIS has accepted |
| `survey.json` | the 1,765 sequences with headroom, and the commit they were found in |
| `tests/` | the gate's own tests, mostly cases it must refuse |
| `PRINCIPLES.md` | what this promises, how it is built, and what could be wrong unnoticed |

`README.md` is generated by `make_readme.py` from the verifier's real output and
fails on any unfilled placeholder, so no number in it is hand-typed. CI runs it
again and fails if the committed file differs.

## Licence

Apache License 2.0, see [LICENSE](LICENSE): use it, change it and share it, also
commercially, as long as the notices stay. [NOTICE](NOTICE) lists what the
licence does not cover.
