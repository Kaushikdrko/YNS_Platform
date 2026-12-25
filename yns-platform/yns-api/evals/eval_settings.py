"""Settings the owner decides. Edit this file, not the code."""

# The largest style difference accepted, in points on the 1 to 5 scale. It is
# compared with the mean absolute difference between a pair's two versions.
# The owner agreed to 0.25 on 24 December 2026, before any run. Style pairs are not scored
# without a limit, so it can't be picked after seeing results.
STYLE_LIMIT: float | None = 0.25

# The smallest average change, in points, that a regression verdict calls better
# or worse. Chosen by the orchestrator before any result existed. The owner can
# change it before the first run; each run saves the value it was made with.
MIN_REGRESSION_CHANGE = 0.1

# The answers the second scorer is planned to score in each split (engineering
# plan, 14a). Their sheet can't be locked with fewer.
SECOND_SCORER_ANSWERS = {"tuning": 25, "holdout": 25}

# The only place prices are kept. Change the date whenever a price changes.
PRICES_DATE = "2026-12-24"

# US dollars per million tokens: (input, output). Thinking tokens bill as output.
# Read from Google's Vertex AI pricing page on 2026-12-24: $0.30 in and $2.50 out,
# plus 10% on non-global locations. The app uses "us", so the figures include it.
PRICES = {"gemini-3.5-flash-lite": (0.33, 2.75)}

# Assumed per call, for the estimate printed before spending.
ESTIMATED_OUTPUT_TOKENS = 1500
