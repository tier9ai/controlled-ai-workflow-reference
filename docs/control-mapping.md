# Control mapping

This table maps the reference controls to concrete code and calls out what must change before production. It is an engineering aid, not a certification or a complete control framework.

| Control objective | Reference implementation | Verified behavior | Production extension |
| --- | --- | --- | --- |
| Validate external input | `models.py` | Required fields, types, decisions, and timestamps are checked | Versioned schemas, authentication, authorization, canonicalization |
| Restrict eligible use | `policy.py` | Task allow-list, classification block-list, length, and literal term checks | Approved policy store, DLP, jurisdiction and tenant rules |
| Require accountable release | `approval.py` | Missing, denied, and mismatched approvals stop execution | Signed approval, role checks, expiration, content-hash binding |
| Isolate provider coupling | `providers.py` | Engine depends on a provider protocol | Secret management, timeout, retries, regional routing, retention settings |
| Evaluate before release | `evaluation.py` | Deterministic checks must all pass | Task-specific datasets, calibrated thresholds, safety and grounding checks |
| Preserve decision evidence | `audit.py` | JSONL events store metadata and hashes, not raw content | Immutable centralized storage, access reviews, retention and alerting |
| Fail closed | `engine.py` | Provider, evaluation, and audit failures suppress output | Durable state machine, compensating actions, incident alerts |
| Exercise negative paths | `tests/test_workflow.py` | Gates and failures are tested explicitly | Integration, load, chaos, red-team, recovery, and policy regression tests |

## Useful review questions

- Can any code path invoke a provider before policy and approval succeed?
- Is an approval bound to the exact content and policy version being executed?
- Can an audit failure result in output release?
- Does a retry duplicate external actions or reuse an expired decision?
- Can a reviewer reconstruct why a request was rejected or output suppressed without seeing sensitive content?
- Which task-specific evaluation establishes that an output is useful, not merely well-formed?
- Who owns the operational metric and the rollback decision?

