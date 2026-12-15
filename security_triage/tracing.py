import json
import uuid
from urllib.request import HTTPRedirectHandler, Request, build_opener

ENDPOINTS = {
    "us": "https://api.smith.langchain.com",
    "eu": "https://eu.api.smith.langchain.com",
    "apac": "https://apac.api.smith.langchain.com",
}
PROJECT = "synthetic-security-triage"


def attributes(values):
    return [
        {"key": key, "value": {"stringValue": value}} for key, value in values.items()
    ]


def span(trace_id, name, kind, start, end, inputs, outputs, *, parent=None, tags=None):
    values = {
        "langsmith.span.kind": kind,
        "input.value": json.dumps(inputs),
        "output.value": json.dumps(outputs),
    }
    if tags:
        values["langsmith.span.tags"] = tags
    item = {
        "traceId": trace_id,
        "spanId": uuid.uuid4().hex[:16],
        "name": name,
        "kind": 1,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(end),
        "status": {"code": 1},
        "attributes": attributes(values),
    }
    if parent:
        item["parentSpanId"] = parent
    return item


def trace_spans(
    inputs, output, *, started, finished, lookup_started, lookup_finished, tags
):
    trace_id = uuid.uuid4().hex
    root = span(
        trace_id,
        "triage_alert",
        "chain",
        started,
        finished,
        inputs,
        output,
        tags=tags,
    )
    tool = span(
        trace_id,
        "lookup_evidence",
        "tool",
        lookup_started,
        lookup_finished,
        inputs["alert"],
        inputs["evidence"],
        parent=root["spanId"],
    )
    return [root, tool]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def upload(batch, endpoint, project, key, workspace):
    payload = {
        "resourceSpans": [
            {"scopeSpans": [{"scope": {"name": PROJECT}, "spans": batch}]}
        ]
    }
    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": key,
        "Langsmith-Project": project,
    }
    if workspace:
        headers["X-Tenant-Id"] = workspace
    request = Request(
        f"{endpoint}/otel/v1/traces", data=json.dumps(payload).encode(), headers=headers
    )
    with build_opener(NoRedirect()).open(request, timeout=30) as response:
        result = json.loads(response.read() or b"{}")
    partial = result.get("partialSuccess", {})
    if partial.get("errorMessage") or int(partial.get("rejectedSpans", 0)):
        raise ValueError(
            "LangSmith reported a partial OTLP acceptance; check the demo project before rerunning."
        )
