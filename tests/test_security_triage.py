import json
import unittest
from unittest.mock import MagicMock, Mock, patch

from security_triage.agent import triage
from security_triage.fixtures import incident
from security_triage.seed import examples, silent_failure, upload_examples
from security_triage.tracing import upload


def tool_request(name="lookup_evidence", arguments="{}"):
    return {
        "tool_calls": [
            {
                "id": "demo-tool-call",
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
        ]
    }


class AgentTest(unittest.TestCase):
    def test_agent_passes_tool_output_to_model_and_rejects_unsupported_closure(self):
        case = incident(1)
        final = {
            "content": json.dumps(
                {
                    "disposition": "close",
                    "summary": "Approved.",
                    "evidence_id": "EV-0001",
                }
            )
        }
        model = Mock(side_effect=[tool_request(), final])
        evidence, result = triage(case.alert(), case.lookup_evidence, model)
        tool_message = model.call_args.args[0][-1]
        self.assertEqual(tool_message["role"], "tool")
        self.assertEqual(tool_message["tool_call_id"], "demo-tool-call")
        self.assertEqual(json.loads(tool_message["content"]), evidence)
        self.assertEqual(result["disposition"], "review")

    def test_agent_preserves_supported_model_recommendation(self):
        case = incident(2)
        result = {
            "disposition": "close",
            "summary": "Approval matches.",
            "evidence_id": "EV-0002",
        }
        model = Mock(side_effect=[tool_request(), {"content": json.dumps(result)}])
        self.assertEqual(triage(case.alert(), case.lookup_evidence, model)[1], result)

    def test_agent_refuses_unregistered_tool_before_lookup(self):
        lookup = Mock()
        with self.assertRaisesRegex(ValueError, "Invalid evidence lookup"):
            triage(
                incident(1).alert(),
                lookup,
                Mock(return_value=tool_request(name="unknown_tool")),
            )
        lookup.assert_not_called()


class SeedTest(unittest.TestCase):
    def test_batch_contains_reproducible_clean_and_silently_mistriaged_alerts(self):
        rows = list(examples(240, 7))
        self.assertEqual(rows, list(examples(240, 7)))
        self.assertEqual(len({row["inputs"]["alert"]["id"] for row in rows}), 240)
        self.assertGreater(sum(map(silent_failure, rows)), 0)
        self.assertEqual(
            {row["outputs"]["disposition"] for row in rows}, {"close", "review"}
        )

    def test_seed_upload_batches_linked_spans_without_reference_labels(self):
        batches = []
        upload_examples(examples(240, 7), batches.append)
        self.assertEqual([len(batch) for batch in batches], [80] * 6)
        roots = []
        for batch in batches:
            for root, child in zip(batch[::2], batch[1::2], strict=True):
                roots.append(root)
                self.assertEqual(root["traceId"], child["traceId"])
                self.assertEqual(root["spanId"], child["parentSpanId"])
                self.assertEqual(root["status"]["code"], 1)
                self.assertNotIn("reference_outputs", json.dumps(root))
        self.assertEqual(len({root["traceId"] for root in roots}), 240)
        self.assertTrue(
            any("seeded-review-candidate" in json.dumps(root) for root in roots)
        )

    @patch("security_triage.tracing.build_opener")
    def test_upload_reports_partial_acceptance_and_targets_otlp_endpoint(
        self, build_opener
    ):
        response = MagicMock()
        response.read.return_value = b'{"partialSuccess":{"rejectedSpans":"1"}}'
        build_opener.return_value.open.return_value.__enter__.return_value = response
        with self.assertRaisesRegex(ValueError, "partial OTLP acceptance"):
            upload([], "https://eu.api.smith.langchain.com", "demo", "test-key", None)
        request = build_opener.return_value.open.call_args.args[0]
        self.assertEqual(
            request.full_url, "https://eu.api.smith.langchain.com/otel/v1/traces"
        )
        self.assertEqual(request.get_header("Langsmith-project"), "demo")
