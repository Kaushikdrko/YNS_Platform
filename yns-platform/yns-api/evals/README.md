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

`tests/unit/test_eval_*.py` check the quote and format rules on synthetic saved
outputs in ordinary `pytest`.
