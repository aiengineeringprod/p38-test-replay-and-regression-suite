# ADR 0001: Cassettes are the regression baseline

- **Status:** Accepted
- **Date:** 2026-12-03

## Context
Agent regressions are often behavioural: a different decision or a different tool call while the
final answer still looks plausible. A pass rate or a final-answer comparison cannot see these.

## Decision
Record each scenario as a versioned cassette with its inputs, every model output, every tool
attempt, every decision and a digest. Replay and regression checks are defined against it.

## Consequences
- Regressions are named at the step where they occur.
- A cassette must be re-recorded deliberately when a behaviour change is intended. The diff is the review artefact.
- The cassette schema is a public contract. Changes need a new `schema_version`.
- Storing tool results means cassettes must never hold real customer data; the fixtures are synthetic.
