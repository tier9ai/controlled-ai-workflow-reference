# Controlled AI Workflow Reference

**Human Approval and Audit Controls for AI Workflows**

An analyst submits a new request with approval for an older one. The workflow stops before calling the provider. With matching approval, the output still must pass validation and audit checks before release.

[Try the interactive scenario](https://www.tier9ai.com/projects/controlled-ai-workflow-reference) · [Explore the six enterprise delivery projects](https://www.tier9ai.com/projects)

A small, runnable reference implementation of the control path around an AI-enabled workflow. It demonstrates how a request can move through deterministic intake policy, explicit human approval, a replaceable provider adapter, pre-release evaluation, and content-minimizing audit logging.

The default provider is local and deterministic. It makes no network calls, needs no API key, and is intentionally **not** presented as an AI model. That keeps the control behavior observable and reproducible.

> This repository is an educational starting point, not a production service or a compliance certification. Production use requires organization-specific identity, authorization, storage, observability, model-risk, privacy, and incident-response controls.

## What the reference demonstrates

| Control | Default behavior |
| --- | --- |
| Typed intake | Rejects malformed request and approval documents before orchestration |
| Policy gate | Allow-lists task types and blocks configured classifications, terms, and oversized input |
| Human approval | Requires a matching, named approval record before provider invocation |
| Provider boundary | Uses a protocol so the local adapter can be replaced without bypassing controls |
| Output evaluation | Checks non-empty output, size, prohibited terms, and an expected prefix |
| Audit trail | Appends state transitions and SHA-256 fingerprints without storing prompt or output text |
| Safe failure | Suppresses output when policy, approval, provider, evaluation, or audit controls fail |

## Quick start

Requirements: Python 3.11 or newer. There are no runtime dependencies.

```bash
git clone https://github.com/Tier9AI/controlled-ai-workflow-reference.git
cd controlled-ai-workflow-reference
make demo
```

The successful demonstration writes an append-only JSONL trail to `artifacts/audit.jsonl` and returns evaluated output on stdout.

Run the same request without approval:

```bash
PYTHONPATH=src python3 -m tier9_workflow.cli \
  --request examples/request-safe.json \
  --pretty
```

It returns `awaiting_approval` with exit code `2`; the provider is not called. Try the blocked classification path:

```bash
PYTHONPATH=src python3 -m tier9_workflow.cli \
  --request examples/request-blocked.json \
  --pretty
```

That returns `rejected` with exit code `3`, also before provider execution.

## Control flow

```mermaid
flowchart LR
    A[Typed intake] --> B{Policy gate}
    B -->|blocked| R[Reject]
    B -->|allowed| C{Human approval}
    C -->|missing| P[Pending]
    C -->|denied| D[Deny]
    C -->|approved| E[Provider adapter]
    E -->|error| F[Fail safe]
    E --> G{Output evaluation}
    G -->|failed| S[Suppress output]
    G -->|passed| H[Release output]
    A -. state events .-> J[(JSONL audit)]
    B -.-> J
    C -.-> J
    E -. fingerprints .-> J
    G -. results .-> J
```

See [Architecture](docs/architecture.md) for trust boundaries and sequence details, and [Control mapping](docs/control-mapping.md) for implementation locations and production extensions.

## Repository layout

```text
config/                 Example policy and evaluation configuration
docs/                   Architecture and control-design notes
examples/               Safe, blocked, approved, and denied sample inputs
src/tier9_workflow/     Minimal workflow implementation
tests/                  Positive and negative-path tests
.github/workflows/      Dependency-free CI check
```

## Run tests

```bash
make check
```

The tests verify the happy path as well as policy rejection, missing or denied approval, mismatched approval, provider failure, evaluation failure, audit failure, and raw-content exclusion from the audit trail.

## Configuration

[`config/policy.example.json`](config/policy.example.json) contains two independent control groups:

- `policy` is evaluated before any provider call.
- `evaluation` is evaluated after provider output but before release.

Configuration is deliberately small and inspectable. A production implementation should load versioned policy from an approved control plane, validate its provenance, and record the policy version with each run.

## Replace the demonstration provider

Implement the `Provider` protocol in [`providers.py`](src/tier9_workflow/providers.py), then inject that adapter when constructing `ControlledWorkflow`. Keep authentication, retries, rate limits, timeouts, and provider-specific data handling inside the adapter. Do not move provider calls ahead of policy or approval gates.

A production adapter should also:

1. Use short-lived credentials from a secrets manager.
2. Apply explicit request timeouts and bounded retries.
3. Record provider and model versions without logging sensitive content.
4. Define retention and training-use settings contractually and technically.
5. Map provider errors to stable internal categories.

## Security and privacy notes

- The audit trail stores request and output fingerprints, sizes, decisions, and stable reason codes—not the original text.
- SHA-256 fingerprints provide correlation and change detection; they do not anonymize low-entropy input. Use keyed hashing when dictionary attacks are a realistic concern.
- The local JSON approval proves control flow, not approver identity. Production approval must come from an authenticated, authorized system and should be bound to request content and policy version.
- Regex-free literal blocked-term checks keep this example understandable; they are not a substitute for data-loss prevention or adversarial-content controls.
- Evaluation examples are deterministic assertions, not a claim of model quality or safety.

See [SECURITY.md](SECURITY.md) for reporting guidance and the explicit security boundary.

## License

MIT. See [LICENSE](LICENSE).

