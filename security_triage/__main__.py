import argparse
import json
import os
from functools import partial
from urllib.error import HTTPError, URLError

from .fixtures import incident
from .seed import examples, silent_failure, upload_examples
from .tracing import ENDPOINTS, PROJECT, upload


def required_env(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Set {name} before running this command.")
    return value


def trace_sender(args):
    return partial(
        upload,
        endpoint=ENDPOINTS[args.region],
        project=args.project,
        key=required_env("LANGSMITH_API_KEY"),
        workspace=os.getenv("LANGSMITH_WORKSPACE_ID"),
    )


def seed(args):
    rows = list(examples(args.count, args.seed))
    if args.examples:
        for row in rows:
            print(json.dumps(row))
    elif args.upload:
        upload_examples(rows, trace_sender(args))
        print(f"LangSmith accepted {len(rows)} synthetic traces for {args.project}.")
    else:
        count = sum(map(silent_failure, rows))
        print(
            f"Generated {len(rows)} synthetic cases, including {count} silent failures. Nothing uploaded."
        )


def run(args):
    from langchain_openai import ChatOpenAI
    from openai import OpenAIError

    from .agent import triage

    model = ChatOpenAI(
        model=args.model,
        api_key=required_env("OPENAI_API_KEY"),
        timeout=45,
        max_retries=0,
    )
    case = incident(args.case)
    try:
        _, result = triage(case.alert(), case.lookup_evidence, model)
    except OpenAIError as error:
        raise SystemExit(
            f"OpenAI request did not complete ({type(error).__name__})."
        ) from None
    print(json.dumps(result, indent=2))


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run a fictional security triage agent or seed sample traces."
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--region", choices=ENDPOINTS, default="us")
    common.add_argument("--project", default=PROJECT)
    command = parser.add_subparsers(dest="command", required=True)
    seed_parser = command.add_parser(
        "seed", parents=[common], help="Generate reproducible synthetic cases."
    )
    seed_parser.add_argument(
        "--count", type=int, choices=range(1, 1001), metavar="1–1000", default=240
    )
    seed_parser.add_argument("--seed", type=int, default=7)
    mode = seed_parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--upload", action="store_true", help="Send synthetic traces to LangSmith."
    )
    mode.add_argument(
        "--examples", action="store_true", help="Print labeled examples as JSONL."
    )
    run_parser = command.add_parser(
        "run", help="Run the tool-calling agent on a fictional alert."
    )
    run_parser.add_argument(
        "--model",
        required=True,
        help="An OpenAI model supporting tool calling and structured output.",
    )
    run_parser.add_argument("--case", type=int, choices=range(1, 7), default=1)
    return parser.parse_args()


def main():
    args = parse_args()
    try:
        (seed if args.command == "seed" else run)(args)
    except HTTPError as error:
        raise SystemExit(
            f"LangSmith rejected the seed upload (HTTP {error.code})."
        ) from None
    except (
        URLError,
        TimeoutError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ) as error:
        raise SystemExit(
            f"{args.command} did not complete ({type(error).__name__})."
        ) from None


if __name__ == "__main__":
    main()
