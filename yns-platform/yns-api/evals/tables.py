"""Markdown formatting shared by the reports."""


def number(value: float | None) -> str:
    return "undefined" if value is None else f"{value:.2f}"


def table(head: list[str], rows: list[list]) -> list[str]:
    lines = [head, ["---"] * len(head), *rows]
    return ["| " + " | ".join(str(cell) for cell in line) + " |" for line in lines] + [""]
