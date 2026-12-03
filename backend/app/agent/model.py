"""Fixture model: a scripted, deterministic stand-in for the LLM. No network or paid call is made."""

from .ports import ModelResult

MODEL_LATENCY_MS = 30
FALLBACK_OUTPUT = '{"action":"final_answer","args":{"answer":"No further action."}}'


class FixtureModel:
    def __init__(self, script: list[str], latency_ms: int = MODEL_LATENCY_MS):
        self._script = script
        self._latency_ms = latency_ms

    async def complete(self, call_index: int, prompt: str) -> ModelResult:
        text = self._script[call_index] if call_index < len(self._script) else FALLBACK_OUTPUT
        return ModelResult(text=text, latency_ms=self._latency_ms)
