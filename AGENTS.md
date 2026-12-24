# YNS Interview Platform

Interview practice for high-school students, college students and recent
graduates, run by the Your Next Steps (YNS) nonprofit. Code lives in
`yns-platform/`: `yns-web` (Next.js) and `yns-api` (FastAPI). CI and deploy
workflows are in `.github/workflows/` at the repo root.

## Product principles

- YNS practice centers on one question: "What problem do you want to solve?"
  Feedback scores substance (specificity, self-awareness, alignment), never
  filler words, accent, eye contact or speaking style. This is what sets it
  apart from recording-based interview tools.
- Feedback quotes the student's own answer and gives a concrete next step, in a
  warm, direct mentor voice. Generic praise such as "good communication" is not
  useful to them.

## Constraints

- Ask before changing the stack (Next.js, FastAPI, Gemini on Vertex AI,
  Firebase Auth, Cloud SQL). Proposing a change while brainstorming is fine.
- There is no row-level security. Every endpoint needs an explicit role or
  ownership check from `app/dependencies.py`, or any student's data is exposed.
- The web app reaches data only through the API. Gemini calls go through
  `call_gemini()` in `app/services/gemini_client.py`.
- Keep secrets out of `NEXT_PUBLIC_*` variables and out of git.
- A push to `main` deploys to staging automatically.
- Staging is for test data only. Local runs share its database and Firebase.

## Checks

```bash
# from yns-platform/yns-api
.venv/bin/python -m pytest -m "not integration"
# from yns-platform/yns-web
npx tsc --noEmit && npm run lint && node --test tests/*.cjs && npm run build
```

`tests/integration` calls real Gemini, which costs money.

## Where to look

Read the one that matches the task. Trust the code if a doc disagrees.

- `yns-platform/docs/architecture.md`: data model, endpoints, flows, auth.
- `yns-platform/docs/local-development.md`: starting and stopping the app and
  the Cloud SQL database.
- `yns-platform/docs/DEPLOYMENT.md`: before touching workflows, Dockerfiles or IAM.
- `yns-platform/docs/migration.md`: history of the move off Supabase. Resume
  files are still in Supabase Storage.
- `yns-platform/docs/champion-dashboard.md`: the mentor dashboard.
- `yns-platform/docs/cloudsql-schema.sql`: the current schema (`schema.sql` is old).
- `README.md`: product overview and an improvement roadmap, parts of which may
  already be done.

## Known gaps

- `app/sessions/[id]/`, `components/interview/`, `components/report/` and
  `app/actions/session.ts` are unused leftovers. The live flow is `/practice`
  and `/history`.
- `middleware.ts` does not guard `/history`, `/profile` or `/settings` (the API
  still checks tokens).
- `google-genai` is not pinned in `requirements.txt`.
