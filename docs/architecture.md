# Architecture

## Purpose

This reference isolates the controls surrounding a generated output so their order and failure behavior are easy to inspect. The implementation is synchronous and local by design. It favors explicit state transitions over framework features.

## Components and trust boundaries

| Component | Responsibility | Trust assumption |
| --- | --- | --- |
| CLI / intake model | Parse external JSON and create typed records | Input is untrusted until validated |
| Policy engine | Apply deterministic pre-provider rules | Configuration has been reviewed and is authentic |
| Approval gate | Require a decision tied to the request ID | Example file is syntactically valid, not identity-proofed |
| Provider adapter | Translate approved requests into provider operations | Provider output and failures remain untrusted |
| Output evaluator | Decide whether provider output can be released | Checks are necessary but not sufficient for production safety |
| Audit sink | Persist ordered evidence about control decisions | Local append is available and writable |

The engine treats provider output as untrusted until evaluation passes. It also treats audit availability as a release dependency: if a required audit write fails, output is suppressed.

## Request sequence

```mermaid
sequenceDiagram
    actor U as Requester
    participant W as Workflow
    participant A as Audit sink
    participant P as Policy engine
    actor H as Human approver
    participant V as Provider adapter
    participant E as Output evaluator

    U->>W: Validated request
    W->>A: intake_received (hash + metadata)
    W->>P: Evaluate policy
    P-->>W: allow / reject + reasons
    W->>A: policy_evaluated
    alt rejected
        W-->>U: rejected, no provider call
    else approval missing
        W->>A: approval_pending
        W-->>U: awaiting_approval
    else approval supplied
        H-->>W: structured decision
        W->>A: approval_accepted / denied
        alt approved
            W->>V: generate
            V-->>W: untrusted output
            W->>A: output hash + provider ID
            W->>E: evaluate
            E-->>W: checks + decision
            W->>A: evaluation result
            alt checks passed and audit available
                W-->>U: release output
            else any check or audit failed
                W-->>U: failed_safe, suppress output
            end
        else denied
            W-->>U: denied, no provider call
        end
    end
```

## State outcomes

- `completed`: Every configured gate passed and the audit evidence was written.
- `rejected`: Intake policy blocked the request before approval or provider use.
- `awaiting_approval`: Policy allowed the request, but no matching approval was supplied.
- `denied`: A denial or mismatched approval prevented provider use.
- `failed_safe`: A provider, evaluation, or audit boundary failed; no output is released.

The example does not persist a database-backed state machine. A production workflow should persist state with optimistic concurrency or idempotency keys so retries cannot duplicate provider actions or reuse stale approvals.

## Data minimization

Audit events include:

- stable event and run identifiers;
- request ID, task type, requester, and classification;
- input/output character counts and SHA-256 fingerprints;
- policy reason codes, approval state, provider ID, and evaluation booleans.

Audit events exclude the request body and provider output. Metadata supplied with the request is also excluded by default because callers may place sensitive values there.

## Production extensions

1. Authenticate the requester and authorize task, data, and destination separately.
2. Bind approvals to the request-content hash, policy version, expiration, and approver identity.
3. Store workflow state and audit evidence in durable, access-controlled systems.
4. Add timeouts, circuit breaking, idempotency, rate limiting, and bounded retries.
5. Add schema, privacy, safety, grounding, and task-specific quality evaluations.
6. Route high-risk or uncertain results to a release reviewer.
7. Add metrics for policy rejections, approval latency, evaluation failures, and business outcomes.
8. Exercise rollback and incident-response procedures before production launch.

