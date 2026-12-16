import argparse
import json
import os
import random
import time
from functools import partial
from urllib.error import HTTPError, URLError

from .fixtures import incident
from .tracing import ENDPOINTS, PROJECT, trace_spans, upload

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


def upload_batch(rows, region, project):
    key = os.getenv("LANGSMITH_API_KEY")
    if not key:
        raise SystemExit("Set LANGSMITH_API_KEY before uploading traces.")
    send = partial(
        upload,
        endpoint=ENDPOINTS[region],
        project=project,
        key=key,
        workspace=os.getenv("LANGSMITH_WORKSPACE_ID"),
    )
    try:
        upload_examples(rows, send)
    except HTTPError as error:
        raise SystemExit(
            f"LangSmith rejected the seed upload (HTTP {error.code})."
        ) from None
    except (URLError, TimeoutError, ValueError) as error:
        raise SystemExit(
            f"Seed upload did not complete ({type(error).__name__})."
        ) from None


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate reproducible synthetic traces."
    )
    parser.add_argument("--region", choices=ENDPOINTS, default="us")
    parser.add_argument("--project", default=PROJECT)
    parser.add_argument(
        "--count", type=int, choices=range(1, 1001), metavar="1–1000", default=240
    )
    parser.add_argument("--seed", type=int, default=7)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--upload", action="store_true", help="Send synthetic traces to LangSmith."
    )
    mode.add_argument(
        "--examples", action="store_true", help="Print labeled examples as JSONL."
    )
    return parser.parse_args()


def main():
    args = parse_args()
    rows = list(examples(args.count, args.seed))
    if args.examples:
        for row in rows:
            print(json.dumps(row))
    elif args.upload:
        upload_batch(rows, args.region, args.project)
        print(f"LangSmith accepted {len(rows)} synthetic traces for {args.project}.")
    else:
        count = sum(map(silent_failure, rows))
        print(
            f"Generated {len(rows)} synthetic cases, including {count} silent failures. Nothing uploaded."
        )


if __name__ == "__main__":
    main()
