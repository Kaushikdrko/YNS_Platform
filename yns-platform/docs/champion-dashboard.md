# Champion Dashboard

One page — `/champion/dashboard` — that lets an authorized champion see every
student in the organization, search them, filter by activity, and open a small
read-only details panel.

Champions are **not** assigned students. Every authorized champion sees the same
organization-wide data; the only champion-specific information on the page is
their own name and role in the header.

## Authorization

Champion access is an **email allowlist**: `ADMIN_EMAILS` in
`yns-api/app/admin_emails.py`. The signed-in account must also have that email
**verified** (`email_verified` is true in the ID token). Nothing else grants
access — not a database column, not a role claim. Sign-up always creates a plain
student account.

A listed person whose account is unverified can fix it themselves: sign in as a
student, choose **Verify email** in Settings, click the emailed link, then sign
out and back in so the new token carries the change.

Sign-up with `OTP_BYPASS` on still sends and checks a real code for a listed
email. Other bypass sign-ups are created unverified. The API also refuses to start with the bypass on outside the staging
project (`app/config.py`).

```python
# yns-api/app/admin_emails.py
ADMIN_EMAILS: list[str] = [
    "klyne@yournextsteps.org",
]
```

To grant access, add the address the person signs in with and redeploy the API.
To revoke it, delete the line: the list is consulted on every request, so it
takes effect as soon as the new revision is live. Comparison goes through
`is_admin_email()` and ignores letter case and surrounding whitespace, so
`User@Example.com` here matches a token issued for `user@example.com`.

Being on the list **adds** the champion experience; it does not take the student
one away. The same account can use either dashboard, and which one it enters is
the mode the user picked on the login page — see *Choosing an experience* below.

Enforcement happens in three places. Only the last one is a security boundary;
the backend does not trust either frontend gate:

| Layer | File | What it does |
|---|---|---|
| Frontend hint | `yns-web/middleware.ts` | Redirects signed-out users to `/sign-in`, and to `/dashboard` when the `yns-role` cookie says `student`. The cookie only ever records the API's answer, so it can rule champion access out, never in |
| Frontend guard | `yns-web/components/champion/ChampionAccessGuard.tsx` | Calls `GET /api/auth/champion-access` before the dashboard shell renders; sends non-champions to `/dashboard`, signed-out users to `/sign-in`, and offers a retry if the check itself fails |
| Backend | `yns-api/app/dependencies.py` → `require_champion_user` | Rejects every `/api/champion/*` request whose token email is not allowlisted and verified (401 / 403) |

Both API checks use `is_champion()`. The email is the token's own `email` claim,
never a value from the request or from `user_metadata`, so a caller cannot
authorize themselves with somebody else's address. A token with no email, or an
unverified one, is unauthorized.

### Choosing an experience

`/sign-in` has a Student / Champion segmented control
(`components/auth/LoginModeSelector.tsx`) that defaults to Student and shares a
single credentials form. The mode changes nothing about authentication — it only
decides what happens next, in `getPostLoginRedirect(uid, mode)`
(`lib/services/auth.ts`):

- **Student** — unchanged behaviour: `/onboarding` when `onboarding_completed`
  is false, otherwise `/dashboard`. Being an allowlisted champion does not
  interfere.
- **Champion** — asks `GET /api/auth/champion-access`, then goes to
  `/champion/dashboard`. If the answer is no, the user stays on the login page
  with "This account does not have Champion access." and a *Continue as Student*
  button; they are already signed in, so they are not signed out. A failed
  request (network/server) says so and offers a retry rather than silently
  routing them to the student dashboard.

`GET /api/auth/champion-access` answers `{"authorized": bool}` for the caller's
own token only. It never returns the list, and it cannot be used to ask about
another account.

### Row Level Security

The RLS policies in `rls-policies.sql` are all student-self-scoped
(`user_id = auth.uid()`), so they cannot serve a cross-student aggregate. The
dashboard queries therefore run over `DATABASE_URL` through SQLAlchemy, which
connects as the table owner and is not subject to RLS — exactly the path the
existing admin-only endpoints (for example `GET /api/career-profiles`) already
use.

**No RLS policy changes are required, and none were made.** The browser never
queries these tables directly; it only ever calls the authorized API. If the
anon-key client is ever given champion read access, that would need new
policies — deliberately not done here, because it would widen access to student
data beyond the API.

## API

All routes are mounted under `/api/champion` and require an allowlisted, verified email.

```
GET /api/champion/me
GET /api/champion/students?search=&status=&range=&sortBy=&sortOrder=&page=&pageSize=
GET /api/champion/students/{studentId}?range=
```

| Parameter | Allowed values | Default |
|---|---|---|
| `search` | free text, max 100 chars | none |
| `status` | `all`, `active`, `inactive`, `never_started` | `all` |
| `range` | `7d`, `30d`, `school_year`, `all_time` | `30d` |
| `sortBy` | `fullName`, `questionsAnswered`, `interviewsCompleted`, `practiceTime` | `fullName` |
| `sortOrder` | `asc`, `desc` | `asc` |
| `page` | 1–10000 | `1` |
| `pageSize` | 1–100 | `25` |

Anything outside these sets is rejected with a 422 before it reaches the
database. Sort fields are mapped through an allowlist
(`domain.SORT_COLUMNS`) — the ORDER BY clause is the only interpolated SQL
fragment anywhere, and it can only ever contain a value from that dict. Every
other request value is a bound parameter. Search terms have their `%`, `_` and
`\` escaped so a search for `%` matches a literal percent sign instead of every
student.

## How each number is calculated

Everything is aggregated in Postgres. The browser receives one page of students
and never does any counting.

| Field | Source |
|---|---|
| Student list | `app_users` where `user_type` is a student type |
| Full name | `app_users.name`, falling back to `email` when blank |
| Questions answered | `interview_turns` with a non-null `answer_text`, joined to the student's sessions |
| Interviews completed | `interview_sessions` with `status = 'completed'` |
| Practice time | `SUM(completed_at - started_at)` over completed sessions |
| Grade / year | latest `career_profiles.grade_level` |
| Student type | `app_users.user_type`, mapped to a readable label |
| Email | `app_users.email` |

### Activity status

Defined once, in `app/api/champion/domain.py`, and enforced in SQL:

- **Active** — answered a question or completed an interview *inside the
  selected range*.
- **Inactive** — has lifetime activity but none inside the range.
- **Never Started** — zero questions, zero interviews and zero practice time,
  ever. Widening the range never moves a student out of this bucket.

### School year

Treated as starting **1 August**. Before August the range starts on the previous
1 August.

## Known limitations

These are schema gaps, not bugs. The drawer shows an honest "Not provided"
rather than a plausible-looking wrong value.

1. **`school` is not stored anywhere.** The nearest column,
   `career_profiles.colleges_preparing_for`, holds the colleges a student is
   *preparing for* — displaying it as their school would be wrong. Fix: add
   `app_users.school text` (or `career_profiles.school`) and populate it during
   onboarding, then read it in `service.get_student_details`.
2. **`phone` is not stored anywhere.** Onboarding never collects it. Fix: add
   `app_users.phone text`.
3. **Practice time is derived, not recorded.** No column stores session
   duration, so it is computed from a completed session's wall-clock span. A
   student who leaves a tab open and finishes hours later would inflate the
   total, so each session contributes at most `MAX_SESSION_SECONDS` (4 hours).
   Practice time is deliberately **never** inferred from question count. Fix:
   persist the real elapsed time the client already tracks (`totalTimeSeconds`
   in `lib/services/interview-feedback.ts` currently only reaches localStorage).
4. **In-progress sessions contribute no practice time**, because they have no
   `completed_at`. Their answered questions still count.
5. **Champions are identified by an email allowlist, not by a database column.**
   A champion whose `app_users.user_type` is a student type will also appear in
   the student list — which is correct for someone who uses both experiences,
   but not for a champion-only account. Fix: add an `app_users.role` column and
   filter on it.

## Indexes

Migration 0013 adds `interview_turns_answered_idx`, a partial index on answered
questions. The list counts answers from it alone, without reading their text
(`docs/benchmarks/15b-champion-indexes.md`). A change to the query's test for a
blank answer must change the index too.

The indexes in `docs/champion-dashboard.sql` are optional and not in the
migrations: a trigram extension and index for the search box (a leading-wildcard
`ILIKE` cannot use a btree index) and composite indexes for the other aggregates.

### Scaling note

Activity filtering and sorting by any of the three metric columns both depend on
the aggregate, so the query aggregates before it paginates. That is the right
trade-off for a roster in the hundreds or low thousands, which is what this
organization has. If it ever reaches tens of thousands of students, replace the
`turn_totals` / `session_totals` CTEs with a per-student rollup table refreshed
on a schedule; the API contract would not change.

## Verifying locally

The unit and API tests run with no database:

```bash
cd yns-platform/yns-api && python -m pytest -m "not integration"
```

The SQL itself is covered by `tests/integration/test_champion_queries.py`, which
runs when the local test database is up (see
[local-development.md](local-development.md#checks)).
