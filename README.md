# Security triage agent

Try a read-only, tool-calling security triage agent and use LangSmith Engine to investigate silent failures. The agent looks up fictional evidence and recommends closing an alert or sending it to a human analyst. It never closes an alert, changes access, or connects to security systems.

**The seeder** generates 240 reproducible example traces, including intentionally incorrect closures that still have a successful trace status. It does not call an LLM. **The live agent** uses open-source [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview) with LangChain's OpenAI integration. The only available tool looks up fixture evidence, and the agent checks that its structured recommendation cites the returned record. The seeder never imports or runs the agent. You can run the agent without generating or uploading any seed traces.

## Run the live agent

Use Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). Set `OPENAI_API_KEY` and set `OPENAI_MODEL` to an OpenAI model available to your account that supports tool calling. Use `--case 1` for an alert without matching approval and `--case 2` for one with matching approval.

```bash
uv sync --locked
uv run --locked python -m security_triage.run --model "$OPENAI_MODEL" --case 1
```

Deep Agents calls the read-only fixture tool and returns a structured recommendation with an evidence record ID. The model may take more than two calls, up to five per run. The command sends only fictional inputs to OpenAI. If the model recommends closing an alert without matching approval, the command prints `review` instead. This is a demonstration, not a production triage policy.

To record the live model and tool calls in LangSmith, set `LANGSMITH_API_KEY` and, if needed, `LANGSMITH_WORKSPACE_ID` as in the seed walkthrough. Set `LANGSMITH_ENDPOINT` to your [workspace's region endpoint](https://docs.langchain.com/langsmith/regions-faq) if it is outside US Cloud. Enable native tracing and keep the live runs separate from the seed batch:

```bash
LANGSMITH_TRACING=true LANGSMITH_PROJECT=security-triage-live \
  uv run --locked python -m security_triage.run --model "$OPENAI_MODEL" --case 1
```

## Seed traces in LangSmith

Use Python 3.10 or newer. From the repository root, preview the batch without credentials or network calls:

```bash
python3 -m security_triage.seed
```

Set `LANGSMITH_API_KEY` in your shell to a key for a dedicated demo workspace. If the key can access multiple workspaces, set `LANGSMITH_WORKSPACE_ID` as well. Do not put keys in source files or commit them. For LangSmith Cloud, select `us`, `eu`, or `apac` to match your workspace.

Start with six traces in a smoke-test project, then seed the full batch in a separate project:

```bash
python3 -m security_triage.seed --upload --region us --count 6 --project security-triage-smoke
python3 -m security_triage.seed --upload --region us --project security-triage-demo
```

Open `security-triage-demo` in LangSmith. Look for 240 root runs named `triage_alert`, each with a `lookup_evidence` child. A successful upload confirms API acceptance; allow time for traces to appear. Rerunning the command adds another batch. The seeder uploads via OTLP/HTTP, without a model key, a collector, or Agent Server.

## Turn a failure into a regression test

1. In `security-triage-demo`, open [Ask Engine](https://docs.langchain.com/langsmith/ask-engine) and ask: “Find successful `triage_alert` traces that recommend closure when `inputs.evidence.matching_approval` is false. Link three examples and explain what the lookup actually showed.” To see what Engine finds without a prompt, separately enable [Engine recommendations](https://docs.langchain.com/langsmith/engine-setup) for the demo project.
2. Ask Engine to draft an online evaluator: “Fail if the output recommends closure without matching approval, or claims approval that the evidence doesn't support. Use `inputs.evidence` and the root output. Don't use trace status as a quality signal.” Check supported closures and unsupported closures before saving. Evaluator execution and Ask Engine require their own workspace access and inference setup.
3. Create an [automation rule](https://docs.langchain.com/langsmith/rules) to route root traces tagged `seeded-review-candidate` to an annotation queue. Apply it to past traces to include the seed batch. The tag keeps the demo repeatable; on your own agent, use a failing evaluator score instead. Add reviewed cases to a dataset with the corrected expected disposition and use them in a [pytest check in CI](https://docs.langchain.com/langsmith/pytest).

To generate local labeled examples without uploading anything:

```bash
python3 -m security_triage.seed --examples > local-examples.jsonl
```

## Project layout

- `security_triage/agent.py`: Importable Deep Agents graph builder and recommendation checks
- `security_triage/run.py`: Standalone CLI for running the live agent
- `security_triage/fixtures.py`: Fictional alert and evidence fixtures
- `security_triage/seed.py`: Standalone CLI for generating and uploading synthetic traces
- `security_triage/tracing.py`: OTLP trace encoding and upload
- `tests/`: Local tests of agent behavior, seed data, and trace upload

```bash
LANGSMITH_TRACING=false uv run --locked python -m unittest discover -s tests -v
```
