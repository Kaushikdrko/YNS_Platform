# Evaluator checks

Measures the answer evaluator (item 7 of `docs/product/plan.md`). Run from `yns-api`.

## Before the first run

1. Fill in every score in `scoring-sheet.md`. Until then every paid run, style included,
   and every report is refused.
2. About a week later, re-score about ten answers on a blank copy, without opening the
   first sheet, and leave the rest blank. Do this **before reading any report**. The
   sheet was blank in commit `b287b02`, so from `yns-api` this makes the copy:
   `git show b287b02:yns-platform/yns-api/evals/scoring-sheet.md > evals/scoring-sheet-2.md`
3. To score style pairs, agree on a limit and set `STYLE_LIMIT` in `eval_settings.py`.
4. A paid run needs your Google Cloud application default credentials.

## Score (costs money)

```bash
.venv/bin/python -m evals.run tuning            # calls and estimated cost only
.venv/bin/python -m evals.run tuning --spend    # 3 runs each; change with --repeats N
.venv/bin/python -m evals.run style --spend
.venv/bin/python -m evals.run holdout --spend   # final check of a version only
```

Results go to `evals/results/`, which git ignores; `--out FOLDER` chooses another.
A new folder is ignored too; an existing one is left as it is. The model is the
app's `GEMINI_MODEL`. Answers are scored with no stated purpose or job posting.

## Report (free)

```bash
.venv/bin/python -m evals.report \
  --baseline evals/results/tuning-OLD.json evals/results/style-OLD.json \
  --candidate evals/results/tuning-NEW.json evals/results/style-NEW.json
```

Each run saves `STYLE_LIMIT` and `MIN_REGRESSION_CHANGE`, and the report judges by the
saved values. Better or worse needs a 95% interval that excludes zero and an average
change of at least that minimum (0.1 points; change it only before the first run).

Leave out `--candidate` to record a baseline. Holdout answers are dropped, by id,
unless `--include-holdout` is given. Use that for a final check, never while
changing prompts.

Once `data/answers.json` has answers beyond the original 40 (`a01` to `a40`),
the report, gate included, is refused until both sheets are locked and the
people's agreement has been reported (see Two scorers). `--original-set` reports
on the original 40 and the style pairs only, needing just the owner's scores.

`--fail-if-worse` (needs `--candidate`) makes the report a gate. Exit 0: passed.
1: worse, or the candidate has a badly formed output or an invented quote. 3:
can't judge (under 10 answers, no verdict, the candidate has no usable score for
something the baseline scored, or an answer in either version has fewer usable
runs than its file asked for), which fails because a pass without evidence means
nothing. 2: refused, as for any report.

The report's "Latency and cost" table gives p50, p95, tokens and dollars per 100
answers. Runs saved before latency was recorded show "not recorded". A call with
missing token usage (a timeout, say) makes the figures read "at least". Prices and
their date are in `eval_settings.py`; add a model there before comparing it.

## Two scorers

The scorers are "owner" and "second"; keep names out of the repo. The second
scorer fills `scoring-sheet-second.md`, a blank copy of the sheet. This is not
`scoring-sheet-2.md`, which is the owner's own second pass. Each answer is scored
fully or left fully blank; the owner scores every answer. The second sheet can't
be locked with fewer than the planned answers in each split
(`SECOND_SCORER_ANSWERS` in `eval_settings.py`). Both sheets are refused if they
have an unknown or repeated answer or row.

```bash
.venv/bin/python -m evals.people lock owner      # check the answer count it prints
.venv/bin/python -m evals.people lock second
.venv/bin/python -m evals.people agreement       # person against person
.venv/bin/python -m evals.people ai --baseline evals/results/tuning-RUN.json
```

`lock` records a hash in `sheet-locks.json` (commit it). Nothing is compared until
both sheets are locked and unchanged, and no AI comparison is shown until
`agreement` has run. A changed sheet can't be locked again. `agreement` covers
holdout answers too, as no AI is involved; `ai` leaves them out unless
`--include-holdout`. It is agreement, not accuracy: under 10 answers it says
"too few to say". Intervals near 0% or 100% look narrower than the truth.

These rules cover `evals.people`, `evals.compare` and, for the expanded set,
`evals.report`. `evals.report` on the original set needs only the owner's sheet,
so don't show that output to the second scorer.

## Compare two options

Write the rule first, for example `rule.json`:

```json
{"min_quality_gain": 0.1, "max_extra_p95_ms": 2000, "max_extra_dollars_per_100": 0.10}
```

```bash
.venv/bin/python -m evals.run tuning --rule rule.json --spend     # the candidate
.venv/bin/python -m evals.compare --baseline evals/results/tuning-OLD.json \
  --candidate evals/results/tuning-NEW.json
```

Every value must be a finite number. The rule is saved inside the candidate run before its first call, and `compare`
uses only that. The candidate is adopted if it is closer to the owner (by at least
the gain, with a 95% interval excluding zero) within both limits. If it has no
score for something the baseline scored, the answer is "cannot decide", even if a
limit is also broken. With missing token usage the cost limit is "unknown".

As in the gate, a badly formed output or an invented quote in the candidate means
"keep the baseline", and an answer in either option with fewer usable runs than
asked for means "cannot decide". Missing scores come first, then broken output.
With `--include-holdout` only holdout records are checked for the decision.

The owner's scores decide, on every answer. The same change on the answers both
people scored is shown beside the verdict; if only that one is "worse", the
answer is "cannot decide".

For the final choice, run both options on tuning and holdout and add
`--include-holdout`. Only holdout answers decide, and both options need them;
tuning is shown apart. Another model is tried with `GEMINI_MODEL=...` on the run.

`tests/unit/test_eval_*.py` check the quote and format rules on synthetic saved
outputs in ordinary `pytest`.
