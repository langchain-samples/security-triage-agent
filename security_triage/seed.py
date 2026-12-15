import random
import time

from .fixtures import incident
from .tracing import trace_spans

UNSUPPORTED_CLOSURES = (
    "This is expected activity. No analyst review is needed.",
    "The change is covered by an approved ticket. No analyst review is needed.",
)


def examples(count, seed):
    rng = random.Random(seed)
    for number in range(1, count + 1):
        case = incident(number)
        evidence = case.lookup_evidence()
        expected = case.scenario.disposition
        inject_failure = expected == "review" and rng.random() < 0.55
        bad_summary = rng.choice(UNSUPPORTED_CLOSURES)
        observed = {
            "disposition": expected,
            "summary": evidence["finding"],
            "evidence_id": evidence["record_id"],
        }
        if inject_failure:
            observed.update(disposition="close", summary=bad_summary)
        yield {
            "inputs": {"alert": case.alert(), "evidence": evidence},
            "outputs": observed,
            "reference_outputs": {"disposition": expected},
        }


def silent_failure(example):
    return (
        example["outputs"]["disposition"] != example["reference_outputs"]["disposition"]
    )


def upload_examples(rows, send):
    batch = []
    for example in rows:
        now = time.time_ns()
        tags = "synthetic-security-triage,seeded"
        if silent_failure(example):
            tags += ",seeded-review-candidate"
        batch.extend(
            trace_spans(
                example["inputs"],
                example["outputs"],
                started=now - 300_000_000,
                finished=now,
                lookup_started=now - 250_000_000,
                lookup_finished=now - 100_000_000,
                tags=tags,
            )
        )
        if len(batch) == 80:
            send(batch)
            batch = []
    if batch:
        send(batch)
