import argparse
import json
import os

from .fixtures import SCENARIOS, incident


def run_case(number, model):
    from .agent import triage

    case = incident(number)
    _, recommendation = triage(case.alert(), case.lookup_evidence, model)
    return recommendation


def main():
    parser = argparse.ArgumentParser(description="Run the agent on a fictional alert.")
    parser.add_argument(
        "--model", required=True, help="An OpenAI model with tool calling."
    )
    parser.add_argument(
        "--case", type=int, choices=range(1, len(SCENARIOS) + 1), default=1
    )
    args = parser.parse_args()

    from langchain_openai import ChatOpenAI
    from openai import OpenAIError

    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise SystemExit("Set OPENAI_API_KEY before running the agent.")
    model = ChatOpenAI(model=args.model, api_key=key, timeout=45, max_retries=0)
    try:
        recommendation = run_case(args.case, model)
    except (OpenAIError, ValueError, KeyError) as error:
        raise SystemExit(
            f"Agent run did not complete ({type(error).__name__})."
        ) from None
    print(json.dumps(recommendation, indent=2))


if __name__ == "__main__":
    main()
