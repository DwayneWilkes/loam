"""Individual pre-run gates (framework in loam.gates).

Each gate takes a context dict; missing prerequisites raise NotRunnable,
which the framework reports as FAIL (never skip).
"""

from loam import config as config_mod
from loam import probe
from loam.gates import GateResult, NotRunnable


def token_budget_gate(ctx: dict) -> GateResult:
    """Worst-case probe prompt must tokenize under the limit and end with the
    answer cue (prerun-gates spec, token-budget requirement)."""
    for key in ("config_path", "tokenizer", "token_limit"):
        if key not in ctx:
            raise NotRunnable(f"token_budget_gate: missing ctx['{key}']")
    world = config_mod.load(ctx["config_path"])
    tokenizer = ctx["tokenizer"]
    limit = ctx["token_limit"]

    worst_artifact = "x" * world.world.recap_cap_chars
    longest_question = max((f.question for f in world.facts), key=len)
    prompt = probe.build_probe_prompt(worst_artifact, longest_question)

    if not prompt.endswith(probe.ANSWER_CUE):
        tail = prompt[-40:]
        return GateResult(
            name="token_budget", passed=False,
            detail=f"prompt does not end with answer cue; trailing: {tail!r}",
            reason="wrong_final_position")

    measured = tokenizer(prompt)
    if measured > limit:
        return GateResult(
            name="token_budget", passed=False,
            detail=f"worst-case prompt is {measured} tokens, limit {limit}",
            reason="over_budget")
    return GateResult(name="token_budget", passed=True,
                      detail=f"worst-case {measured} tokens under limit {limit}")
