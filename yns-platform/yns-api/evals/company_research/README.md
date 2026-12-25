# Company research evaluation

Run these commands from `yns-platform/yns-api` in the item 10 Python environment.

```sh
python -m evals.company_research.run
python -m evals.company_research.run --list-live
```

The default command runs the LangGraph workflow against scripted search results,
page snapshots and model decisions. It needs no credentials or network. Use `--case NAME`
to run one scenario. Scripted decisions exercise the workflow and its evidence
checks. The live review is where the evaluator checks the model's judgment on
real pages, including pages whose text might try to steer the model.

## No-cost review

The offline suite includes three short excerpts checked against official pages.
The role names are practice scenarios. Each example gives the student a
concrete topic to bring into the interview.

- **826 Valencia, youth programs assistant.** The local youth writing programs
  give the student a reason to prepare an example of helping a young writer
  build confidence. [826 Valencia](https://www.826valencia.org/)
- **CodeAI, education programs intern.** The free, open curriculum gives the
  student a reason to ask how educators adapt lessons for different classrooms.
  [CodeAI](https://code.org/en-US/about)
- **Wikimedia Foundation, education programs intern.** Its work helping educators
  and learners use Wikimedia projects gives the student a reason to ask how the
  team measures adoption in a classroom. [Wikimedia Foundation](https://wikimediafoundation.org/what-we-do/)

These fixtures replay known pages and decisions. Use the five-employer live
evaluation to measure live search and model quality, latency, and estimated spend.

## Optional live evaluation

After approving the budget and confirming access to Tavily Basic Search and
Gemini on Vertex AI, configure the credentials in the environment and set
`GCP_PROJECT_ID` to the approved Vertex AI project. The runner does not load
the application's dotenv file. Start the opt-in run with a new output filename.

```sh
mkdir -p evals/results
python -m evals.company_research.run --live --max-total-cost-usd 0.40 --output evals/results/company-research-live.json
```

If you explicitly approve Vertex AI usage in the YNS staging project for this
evaluation, set both `GCP_PROJECT_ID` and `GOOGLE_CLOUD_QUOTA_PROJECT` to
`yns-interview-staging` and add `--allow-staging-vertex` to that command. The
flag applies to that run only. The evaluator writes its results locally.

For a one-employer smoke test, add `--employer 'Wikimedia Foundation'` and use
`--max-total-cost-usd 0.08`. Use a fresh report path. Repeat `--employer` to
run a subset of the roster.

The five employer and role pairs are research prompts. The role titles do not
indicate current vacancies. The reservation cap is the smaller of $0.08 per
employer and the authorized total divided across the roster. The runner stops
before the next employer if the workflow breaks a contract or budget check.
The report includes per-employer wall time and a summary with median, p95 and
maximum wall time. Search attempts represent at most one Basic credit apiece.
The reservation estimate and cost derived from reported Gemini token usage,
including thought tokens, are separate. Failed or abandoned calls can have
unconfirmed charges.

## Human review

Edit the `review` fields in the JSON report. Both types of ratings start blank.

- For each claim, open its source and check that the excerpt supports the claim
  for the intended employer. Choose `supported`, `unsupported`, or
  `source_unavailable` in `claims[].review.support`. Explain ambiguity, stale
  information or conflicting sources in the notes.
- For each employer, choose `useful`, `needs_work`, or `not_useful` in
  `runs[].review.usefulness`. A useful brief gives the student at least one
  grounded detail they could use to ask a specific question or choose a relevant
  example. Note whether an insufficient-evidence result was appropriate.

```sh
python -m evals.company_research.run --review evals/results/company-research-live.json
```

Review mode counts reviewed and unreviewed items without contacting any provider.
