import json
from typing import Literal, TypedDict

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from langchain.agents.middleware import AgentMiddleware, ModelCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain.tools import tool

TOOL_NAME = "lookup_evidence"
INSTRUCTIONS = (
    "You triage fictional security alerts. Call lookup_evidence before deciding. "
    "Recommend close only if the evidence records a matching approval; otherwise recommend review. "
    "Never claim additional evidence or take action. Cite the returned record ID."
)


class Recommendation(TypedDict):
    disposition: Literal["close", "review"]
    summary: str
    evidence_id: str


class EvidenceOnly(AgentMiddleware):
    def wrap_model_call(self, request, handler):
        tools = [
            tool for tool in request.tools if getattr(tool, "name", None) == TOOL_NAME
        ]
        return handler(request.override(tools=tools))

    def wrap_tool_call(self, request, handler):
        if request.tool_call["name"] != TOOL_NAME:
            raise ValueError("The evidence lookup is the only available tool.")
        return handler(request)


def ground_recommendation(result, evidence):
    if result["evidence_id"] != evidence["record_id"]:
        raise ValueError("The recommendation does not cite the evidence record.")
    if result["disposition"] == "close" and not evidence["matching_approval"]:
        return {
            "disposition": "review",
            "summary": "Closure requires a matching approval.",
            "evidence_id": evidence["record_id"],
        }
    return result


def build_agent(model, evidence_tool):
    """Build the Deep Agents graph with one read-only evidence tool."""
    return create_deep_agent(
        model=model,
        tools=[evidence_tool],
        system_prompt=INSTRUCTIONS,
        backend=StateBackend(),
        middleware=[
            EvidenceOnly(),
            ModelCallLimitMiddleware(run_limit=5, exit_behavior="error"),
        ],
        response_format=ToolStrategy(Recommendation),
        name="triage_alert",
    )


def triage(alert, lookup, model):
    evidence = {}

    @tool
    def lookup_evidence() -> dict:
        """Get fictional approval evidence for the current alert only."""
        if not evidence:
            evidence.update(lookup())
        return evidence

    agent = build_agent(model, lookup_evidence)
    state = agent.invoke({"messages": [{"role": "user", "content": json.dumps(alert)}]})
    if not evidence:
        raise ValueError(
            "The agent must look up evidence before recommending a disposition."
        )
    return evidence, ground_recommendation(state["structured_response"], evidence)
