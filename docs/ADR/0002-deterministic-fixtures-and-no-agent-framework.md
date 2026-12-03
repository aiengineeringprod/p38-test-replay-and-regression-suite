# ADR 0002: Deterministic fixtures and no agent framework

- **Status:** Accepted
- **Date:** 2026-12-03

## Context
A replay suite needs exact control of every model call and tool call. Live models and
framework-managed graphs add nondeterminism and hidden control flow that the replay cannot
reproduce.

## Decision
The model and tools are scripted fixtures behind plain `ModelPort` and `ToolPort` protocols. The
engine is a small bounded loop in plain Python. LangChain, LangGraph and MCP are not used here. The
protocols are the seam where a live adapter would go.

## Consequences
- Replays are exact and run offline, with no paid call.
- The suite proves the harness and the engine. It does not measure a live model's quality.
- Adding a live model later means a new adapter and a new recording policy, not a change to the diff logic.
