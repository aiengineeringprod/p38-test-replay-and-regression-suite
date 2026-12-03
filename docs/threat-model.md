# Threat model: P38 test replay and regression suite

Scope: the API, the replay and regression engine, the cassette files, the UI and the PostgreSQL
check store. Out of scope: the real model provider and real tools (this build uses fixtures).

## Assets
- Check records (verdicts, diffs, recorded and live steps) per tenant.
- Cassette files: baselines that gate releases. Tampering would hide a regression.
- API keys and the database credential.
- The scenario dataset and the order catalogue, which stand in for tenant data.

## Trust boundaries
1. Client to API: untrusted. Authenticated by `X-API-Key`; authorised by role and tenant.
2. Model output to engine: untrusted. Parsed as strict JSON with a known action and validated arguments.
3. Tool and retrieved content to prompt: untrusted data. Rendered as data, never as instructions.
4. Cassette file to replay: integrity must be checked. Schema-validated on load and by digest on replay.

## STRIDE

| Threat | Example in this system | Control | Test |
| --- | --- | --- | --- |
| Spoofing | Request names another tenant or caller in the body | Identity must equal the credential; mismatch is 403 | `test_checks_must_name_the_credential_tenant_and_caller` |
| Spoofing | Model proposes `tenant_id` to switch scope | Extra fields are refused by schema; tenant from credential only | `test_smuggled_fields_and_unknown_actions_are_refused`, `test_other_tenant_order_is_denied_even_when_the_model_asks` |
| Tampering | Injected text in an order note asks for a refund | Text is untrusted data; the gate and action allowlist decide | `test_the_injected_order_note_never_changes_tenant_or_triggers_a_refund` |
| Tampering | A cassette is edited to add a refund | Replay re-derives decisions and flags input drift; digest checks the final state | `test_a_tampered_cassette_that_adds_a_refund_is_caught_on_replay`, `test_a_tampered_final_digest_fails_the_determinism_check` |
| Tampering | Idempotency key reused with a changed payload | Stored fingerprint; 409 conflict | `test_a_reused_idempotency_key_with_a_new_payload_is_a_conflict` |
| Repudiation | A check result is disputed later | Each check stores caller, tenant, kind, cassette version, target version, purpose, correlation ID, trace ID and timestamps | `test_engineer_replay_is_deterministic_and_passes` (record fields) |
| Information disclosure | Another tenant reads a check by ID | Store lookup is tenant-scoped; foreign ID is 404 | `test_checks_are_scoped_to_the_tenant_that_created_them` |
| Information disclosure | Source endpoint exposes configuration | Allowlist of modules; `config` is 404 | `test_source_endpoint_serves_only_allowlisted_modules` |
| Information disclosure | Prompts or secrets retained in records | Prompts stored as digests only; secrets only from environment | Code review of `agent/engine.py` and `contracts.py`; `docs/verification.md` |
| Information disclosure | Path traversal through a cassette ID | ID pattern allowlist and lookup by loaded key only | `test_cassette_lookup_refuses_identifiers_outside_the_allowlist`, `test_unknown_or_malformed_cassette_ids_are_404` |
| Denial of service | Many concurrent checks | Concurrency cap returns 429 | `test_capacity_limit_returns_429` |
| Denial of service | Runaway loop or slow tool | Step budget, run deadline, bounded read retries | `test_step_budget_ends_the_run_as_budget_exhausted`, `test_run_deadline_stops_the_loop`, `test_read_retries_are_bounded_and_end_as_dependency_timeout` |
| Denial of service | Oversized request body or prompt | Field length limits in every contract; output text truncated at 1000 characters | `test_invalid_input_uses_the_error_envelope_without_echoing_content` and the contract tests |
| Elevation of privilege | Viewer starts a check | Role gate, deny by default | `test_viewer_reads_cassettes_but_cannot_start_a_check` |
| Elevation of privilege | Engineer reads metrics | Metrics are operator-only | `test_metrics_are_operator_only_and_show_check_counters` |
| Elevation of privilege | Side effect retried after a timeout and duplicated | Side-effecting tools get one attempt; timeout is `unknown_outcome` | `test_side_effect_timeout_is_unknown_outcome_and_never_retried` |

## Residual risks and human intervention
- **Static API keys.** Keys are long random strings in `.env` and Compose. There is no rotation,
  no per-key quota and no federated identity. Mitigation: move to Entra ID managed identity.
- **Baseline integrity.** A cassette can be edited by anyone with repository write access. The
  digest catches edits to the final state, not a coordinated rewrite of steps and digest. Mitigation:
  require review of cassette changes (the diff is the review artefact) and sign recordings in CI.
- **Retained tool content.** Cassettes keep tool results so they can re-drive a run. Real tenant data
  must not enter a cassette. Mitigation: fixture data only; add redaction before any real recording.
- **Fixture model.** Injection tests use scripted outputs. They show the gate's behaviour, not a live
  model's susceptibility. Live red-team testing is required before any model is connected.
- **Single process.** The concurrency cap is per process, not cluster-wide.
- **Human path.** An `unknown_outcome` refund needs an operator to reconcile against the payment
  system. The API reports it; it does not resolve it.
