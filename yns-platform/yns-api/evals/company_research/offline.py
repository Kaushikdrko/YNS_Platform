"""Run the actual workflow with deterministic, network-free dependencies."""

import json
import time
from collections import Counter

from evals.company_research.checks import check_result
from evals.company_research.fixtures import ABSTAIN, Scenario


class FakeTools:
    def __init__(self, scenario: Scenario):
        self.scenario = scenario
        self.calls = []
        self.fetched = {}
        self.requested_urls = []
        self.search_inputs = []
        self.verification_calls = 0
        self.selection_calls = 0
        self._decisions = iter(scenario.decisions)

    def _call(self, operation, timeout_seconds):
        self.calls.append((operation, timeout_seconds))
        if operation == self.scenario.slow_operation:
            # Ignore the adapter's timeout to exercise the workflow's outer deadline.
            time.sleep(timeout_seconds + 0.25)
        if operation == self.scenario.failed_operation:
            raise OSError("Synthetic dependency failure.")

    def search(self, company, job_title, *, timeout_seconds):
        self.search_inputs.append((company, job_title))
        self._call("searches", timeout_seconds)
        return list(self.scenario.search_urls)

    def read_page(self, url, *, timeout_seconds):
        self.requested_urls.append(url)
        self._call("page_reads", timeout_seconds)
        page = self.scenario.pages.get(url)
        if page is None or page.unavailable:
            raise OSError("Synthetic page unavailable.")
        self.fetched[page.final_url] = page.text
        return page.final_url, page.text

    def model(self, prompt, *, timeout_seconds):
        self._call("model_calls", timeout_seconds)
        if self.scenario.failed_operation == "malformed_model":
            return "This is a synthetic malformed response."
        data = json.loads(prompt)
        if data.get("phase") == "select_excerpt":
            self.selection_calls += 1
            assert set(data) == {"phase", "company", "job_title", "pages_read"}
            assert data["pages_read"] and data["pages_read"].keys() <= self.fetched.keys()
        if data.get("phase") == "verify_evidence":
            self.verification_calls += 1
            return json.dumps({"supported": self.scenario.verify_supported})
        return json.dumps(next(self._decisions, ABSTAIN))


def evaluate_case(scenario, research_company, make_limits):
    tools = FakeTools(scenario)
    limits = scenario.limits
    start = time.perf_counter()
    try:
        result = research_company(
            scenario.company, scenario.job_title,
            search=tools.search, read_page=tools.read_page, model=tools.model,
            limits=make_limits(**limits),
        )
    except Exception as error:
        return {
            "case": scenario.name,
            "problems": [f"The workflow raised {type(error).__name__} instead of returning a brief."],
        }

    report = check_result(result, limits, (time.perf_counter() - start) * 1000)
    report["case"] = scenario.name
    problems = report["problems"]
    expected_status = "ready" if scenario.expected_claims else "insufficient_evidence"
    if report["status"] != expected_status:
        problems.append(f"Expected {expected_status}.")
    if scenario.expected_reason is not None and report["reason"] != scenario.expected_reason:
        problems.append(f"Expected fallback reason {scenario.expected_reason}.")

    actual = []
    for claim in report["claims"]:
        url, excerpt = claim["source_url"], claim["excerpt"]
        if not (isinstance(url, str) and isinstance(excerpt, str) and excerpt.strip()):
            continue
        actual.append((url, excerpt))
        if excerpt not in tools.fetched.get(url, ""):
            problems.append("A claim did not match a page actually fetched for this interview.")
    if Counter(actual) != Counter(scenario.expected_claims):
        problems.append("The sourced claims did not match the fixture.")

    observed = Counter(operation for operation, _ in tools.calls)
    for operation in ("searches", "page_reads", "model_calls"):
        if report["metrics"][operation] != observed[operation]:
            problems.append(f"{operation} did not match the observed adapter calls.")
    observed["graph_steps"] = report["metrics"]["graph_steps"] or 0
    observed["selection_calls"] = tools.selection_calls
    observed["verification_calls"] = tools.verification_calls
    for operation, minimum in scenario.min_calls.items():
        if observed[operation] < minimum:
            problems.append(f"The {operation} path was not exercised.")
    for operation, maximum in scenario.max_calls.items():
        if observed[operation] > maximum:
            problems.append(f"The case exceeded its expected {operation} calls.")
    if any(url not in scenario.search_urls for url in tools.requested_urls):
        problems.append("A reader was called on a URL outside the returned search results.")
    if any(inputs != (scenario.company, scenario.job_title) for inputs in tools.search_inputs):
        problems.append("Search was called with inputs other than the company and job title.")
    if any(not 0 < seconds <= limits["timeout_seconds"] for _, seconds in tools.calls):
        problems.append("An adapter did not receive a positive timeout within the workflow budget.")
    return report
