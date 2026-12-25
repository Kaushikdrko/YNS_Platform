"""Checking that a quote really is in what the student wrote."""

import logging
import re

from app.core.schemas.evaluation import TurnEvaluation

logger = logging.getLogger(__name__)

_APOSTROPHES = "'`\u00b4\u2018\u2019\u201a\u201b"
_MARKS = _APOSTROPHES + "\"\u201c\u201d\u201e\u201f\u00ab\u00bb\u2039\u203a"
_SENTENCE_END = ".,;:!? "
_APOSTROPHE_IN_WORD = re.compile(rf"(?<=\w)[{_APOSTROPHES}](?=\w)")
# Passages a writer put in double quotation marks.
_QUOTED = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d|\u00ab([^\u00bb]+)\u00bb')
_ONE_MARK = str.maketrans({mark: '"' for mark in _MARKS})
_ELLIPSIS = r"(?:\[\s*(?:\.{3,}|\u2026)\s*\]|\.{3,}|\u2026)"
_END_ELLIPSES = re.compile(rf"^(?:\s*{_ELLIPSIS})+|(?:{_ELLIPSIS}\s*)+$")


def checked_quote(quote: str | None, *answers: str) -> str | None:
    """``quote`` if one of ``answers`` contains it, otherwise None.

    An answer and the reply to its follow-up are separate texts, so a quote can't
    run from one into the other.

    Spacing, letter case and the style of quotation marks may differ. An
    ellipsis added at either end, marks wrapped around the whole quote, or else
    punctuation added after it, are trimmed off the returned quote.
    """
    text = (quote or "").strip()
    trimmed = _trim(text)
    exact = (text, trimmed, _trim(_unwrap(trimmed)))
    # Then without sentence marks at the end, which models often add.
    shortened = (_trim(_unwrap(item.rstrip(_SENTENCE_END))) for item in exact)
    for candidate in (*exact, *shortened):
        wanted = _normalize(candidate)
        # Whole words only, so a fragment of a longer word doesn't count.
        if re.search(r"\w", wanted) and any(
            # A word includes its apostrophes, so "can" is not in "can't".
            re.search(rf"(?<![\w']){re.escape(wanted)}(?![\w'])", _normalize(answer))
            for answer in answers
        ):
            return candidate
    return None


def check_evaluation_quotes(evaluation: TurnEvaluation, *answers: str) -> tuple[TurnEvaluation, int]:
    """The evaluation without quotes that are in none of ``answers``, and how many went."""
    dimensions = []
    removed = 0
    for dimension in evaluation.dimensions:
        quote = checked_quote(dimension.quote, *answers)
        if quote is None and (dimension.quote or "").strip():
            removed += 1
        dimensions.append(dimension.model_copy(update={"quote": quote}))
    return evaluation.model_copy(update={"dimensions": dimensions}), removed


def log_removed_quotes(task: str, count: int) -> None:
    """Record that quotes were removed, never what they said."""
    if count:
        logger.warning("quotes_removed", extra={"data": {"task": task, "count": count}})


def log_unmatched_prose_quotes(task: str, texts: list[str], answers: list[str]) -> None:
    """Count quoted passages in feedback prose that are in none of ``answers``.

    The text is left alone, because it may be suggesting wording to use.
    """
    count = 0
    for text in texts:
        for found in _QUOTED.finditer(text):
            passage = next(group for group in found.groups() if group is not None)
            if re.search(r"\w", passage) and not checked_quote(passage, *answers):
                count += 1
    if count:
        logger.warning("unmatched_prose_quotes", extra={"data": {"task": task, "count": count}})


def _trim(text: str) -> str:
    return _END_ELLIPSES.sub("", text).strip()


def _unwrap(text: str) -> str:
    if len(text) > 1 and text[0] in _MARKS and text[-1] in _MARKS:
        return text[1:-1].strip()
    return text


def _normalize(text: str) -> str:
    # Apostrophes inside words become "'", and every other mark becomes '"'.
    parts = _APOSTROPHE_IN_WORD.split(text)
    return " ".join("'".join(part.translate(_ONE_MARK) for part in parts).split()).casefold()
