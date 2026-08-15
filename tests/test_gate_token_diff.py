"""Task 6.3 — cross-arm token-diff gate.

Acceptance: prerun-gates/Cross-arm token-diff gate/Extra-arm divergence fails.
"""

from pathlib import Path

from loam.gates_impl import token_diff_gate

FIXTURE = Path(__file__).parent / "fixtures" / "pilot_stub.toml"


def word_tokens(text: str) -> list[str]:
    return text.split()


def base_ctx():
    return {
        "config_path": FIXTURE,
        "tokenize": word_tokens,
        "arm_artifacts": {
            "enacted": "I walked the shore and learned the bell's name.",
            "observed": "Another agent walked a shore in the record I read.",
            "briefed": "A list of facts about a shore and a bell.",
            "none": None,
        },
    }


def test_uniform_constructor_passes():
    result = token_diff_gate(base_ctx())
    assert result.passed is True


def test_arm_conditional_divergence_fails(monkeypatch):
    from loam import probe

    original = probe.build_probe_prompt

    def biased(artifact, question):
        p = original(artifact, question)
        if artifact and "Another agent" in artifact:
            p = p.replace("Question:", "Question (for the observer):")
        return p

    monkeypatch.setattr(probe, "build_probe_prompt", biased)
    result = token_diff_gate(base_ctx())
    assert result.passed is False
    assert "observer" in result.detail or "position" in result.detail


def test_none_arm_empty_slot_passes():
    ctx = base_ctx()
    result = token_diff_gate(ctx)
    assert result.passed is True
    assert "none" in result.detail
