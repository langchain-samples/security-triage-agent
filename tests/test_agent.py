import json
import unittest
from unittest.mock import Mock

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from security_triage.agent import triage
from security_triage.fixtures import incident


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        names = {
            getattr(tool, "name", tool.__name__ if isinstance(tool, type) else None)
            for tool in tools
        }
        if names != {"lookup_evidence", "Recommendation"}:
            raise AssertionError(f"Unexpected model-facing tools: {names}")
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        response = super()._generate(
            messages, stop=stop, run_manager=run_manager, **kwargs
        )
        if any(
            call["name"] == "Recommendation"
            for call in response.generations[0].message.tool_calls
        ):
            evidence = next(
                (
                    json.loads(message.content)
                    for message in messages
                    if isinstance(message, ToolMessage)
                    and message.tool_call_id == "lookup"
                ),
                None,
            )
            if self.expect_evidence and (
                not evidence or not evidence["record_id"].startswith("EV-")
            ):
                raise AssertionError("Expected fixture evidence in the model context")
        return response

    expect_evidence: bool = True


def call(name, args, tool_id):
    return AIMessage(
        content="", tool_calls=[{"name": name, "args": args, "id": tool_id}]
    )


def scripted_agent(case_number):
    case = incident(case_number)
    recommendation = {
        "disposition": "close",
        "summary": "Approved.",
        "evidence_id": f"EV-{case_number:04d}",
    }

    def messages():
        yield call("lookup_evidence", {}, "lookup")
        yield call("Recommendation", recommendation, "finish")

    return case, ScriptedModel(messages=messages()), recommendation


class AgentTest(unittest.TestCase):
    def test_deep_agent_runs_the_lookup_and_blocks_an_unsupported_closure(self):
        case, model, _ = scripted_agent(1)
        lookup = Mock(wraps=case.lookup_evidence)
        evidence, result = triage(case.alert(), lookup, model)
        lookup.assert_called_once_with()
        self.assertEqual(evidence, case.lookup_evidence())
        self.assertEqual(result["disposition"], "review")

    def test_deep_agent_preserves_a_supported_closure(self):
        case, model, recommendation = scripted_agent(2)
        self.assertEqual(
            triage(case.alert(), case.lookup_evidence, model)[1], recommendation
        )

    def test_deep_agent_rejects_a_recommendation_without_a_lookup(self):
        case = incident(2)
        recommendation = {
            "disposition": "close",
            "summary": "Approved.",
            "evidence_id": "EV-0002",
        }
        model = ScriptedModel(
            messages=iter([call("Recommendation", recommendation, "finish")]),
            expect_evidence=False,
        )
        lookup = Mock()
        with self.assertRaisesRegex(ValueError, "must look up evidence"):
            triage(case.alert(), lookup, model)
        lookup.assert_not_called()
