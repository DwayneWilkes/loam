"""Task 6.2 — token-budget gate over the canonical probe-prompt constructor.

Acceptance: prerun-gates/Token-budget gate/Wrong final position fails.
"""

from pathlib import Path

from loam import gates, probe
from loam.gates_impl import token_budget_gate

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


def char_tokenizer(text: str) -> int:
    """Injected tokenizer: 1 token per 4 chars (deterministic test stand-in)."""
    return max(1, len(text) // 4)


def ctx(limit):
    return {
        "config_path": FIXTURE,
        "tokenizer": char_tokenizer,
        "token_limit": limit,
    }


def test_over_budget_worst_case_fails():
    result = token_budget_gate(ctx(limit=50))
    assert result.passed is False
    assert "50" in result.detail  # the limit
    assert any(ch.isdigit() for ch in result.detail.split("limit")[0])


def test_under_budget_passes():
    result = token_budget_gate(ctx(limit=100_000))
    assert result.passed is True


def test_wrong_final_position_fails(monkeypatch):
    def bad_builder(artifact, question):
        return f"Question: {question}\nAnswer:\nRetrieved memory follows."

    monkeypatch.setattr(probe, "build_probe_prompt", bad_builder)
    result = token_budget_gate(ctx(limit=100_000))
    assert result.passed is False
    assert "Retrieved" in result.detail  # names the trailing content


def test_canonical_prompt_ends_with_answer_cue():
    p = probe.build_probe_prompt("some recap", "What is the bell named?")
    assert p.endswith(probe.ANSWER_CUE)
    p_none = probe.build_probe_prompt(None, "What is the bell named?")
    assert p_none.endswith(probe.ANSWER_CUE)
    # none-arm prompt differs from artifact prompt only in the artifact slot
    assert p.replace("some recap", "") == p_none

# Scenarios covered: Over-budget worst case fails
