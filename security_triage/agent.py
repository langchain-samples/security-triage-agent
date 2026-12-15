import json
from urllib.request import Request, build_opener

from .tracing import NoRedirect

TOOL_NAME = "lookup_evidence"
TOOL = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": "Get fictional evidence for the current alert only.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
}
INSTRUCTIONS = (
    "You triage fictional security alerts. Call lookup_evidence before deciding. "
    "Recommend close only if the evidence records a matching approval; otherwise recommend review. "
    "Never claim additional evidence or take action. Return a JSON object containing disposition "
    "('close' or 'review'), summary (one short sentence), and evidence_id (the tool's record_id)."
)


def call_tool(message, lookup):
    calls = message.get("tool_calls") or []
    if len(calls) != 1:
        raise ValueError("Expected one evidence lookup.")
    call = calls[0]
    function = call["function"]
    if (
        call["type"] != "function"
        or function["name"] != TOOL_NAME
        or json.loads(function["arguments"]) != {}
    ):
        raise ValueError("Invalid evidence lookup.")
    evidence = lookup()
    return evidence, {
        "role": "tool",
        "tool_call_id": call["id"],
        "content": json.dumps(evidence),
    }


def ground_recommendation(message, evidence):
    result = json.loads(message["content"])
    if not isinstance(result, dict) or result.get("disposition") not in (
        "close",
        "review",
    ):
        raise ValueError("Invalid recommendation.")
    if result.get("evidence_id") != evidence["record_id"] or not isinstance(
        result.get("summary"), str
    ):
        raise ValueError("Invalid evidence citation.")
    if result["disposition"] == "close" and not evidence["matching_approval"]:
        return {
            "disposition": "review",
            "summary": "Closure requires a matching approval.",
            "evidence_id": evidence["record_id"],
        }
    return {key: result[key] for key in ("disposition", "summary", "evidence_id")}


def triage(alert, lookup, complete):
    messages = [
        {"role": "system", "content": INSTRUCTIONS},
        {"role": "user", "content": json.dumps(alert)},
    ]
    first = complete(
        messages,
        tools=[TOOL],
        parallel_tool_calls=False,
        tool_choice={"type": "function", "function": {"name": TOOL_NAME}},
    )
    evidence, tool_result = call_tool(first, lookup)
    assistant = {
        "role": "assistant",
        "content": first.get("content"),
        "tool_calls": first["tool_calls"],
    }
    final = complete(
        [*messages, assistant, tool_result], response_format={"type": "json_object"}
    )
    return evidence, ground_recommendation(final, evidence)


def openai_complete(key, model):
    def complete(messages, **options):
        body = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": 1024,
            **options,
        }
        request = Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
        )
        with build_opener(NoRedirect()).open(request, timeout=45) as response:
            return json.load(response)["choices"][0]["message"]

    return complete
