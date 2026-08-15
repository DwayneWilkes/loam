"""Individual pre-run gates (framework in loam.gates).

Each gate takes a context dict; missing prerequisites raise NotRunnable,
which the framework reports as FAIL (never skip).
"""

from loam import config as config_mod
from loam import probe
from loam.gates import GateResult, NotRunnable


def token_diff_gate(ctx: dict) -> GateResult:
    """Probe prompts must be identical across arms outside the single
    retrieved-artifact slot; the none arm's slot is empty (prerun-gates spec)."""
    for key in ("config_path", "tokenize", "arm_artifacts"):
        if key not in ctx:
            raise NotRunnable(f"token_diff_gate: missing ctx['{key}']")
    world = config_mod.load(ctx["config_path"])
    tokenize = ctx["tokenize"]
    artifacts: dict = ctx["arm_artifacts"]

    question = world.facts[0].question
    skeletons: dict[str, str] = {}
    for arm, artifact in artifacts.items():
        prompt = probe.build_probe_prompt(artifact, question)
        if artifact:
            if artifact not in prompt:
                return GateResult(
                    name="token_diff", passed=False,
                    detail=f"arm '{arm}': artifact not found verbatim in "
                           f"prompt; constructor mangles the slot",
                    reason="slot_integrity")
            prompt = prompt.replace(artifact, "", 1)
        skeletons[arm] = prompt

    reference_arm, reference = next(iter(skeletons.items()))
    ref_tokens = tokenize(reference)
    for arm, skeleton in skeletons.items():
        toks = tokenize(skeleton)
        if toks != ref_tokens:
            position = next((i for i, (a, b)
                             in enumerate(zip(toks, ref_tokens)) if a != b),
                            min(len(toks), len(ref_tokens)))
            a = toks[position] if position < len(toks) else "<end>"
            b = (ref_tokens[position] if position < len(ref_tokens)
                 else "<end>")
            return GateResult(
                name="token_diff", passed=False,
                detail=f"arms '{arm}' vs '{reference_arm}' diverge outside "
                       f"the artifact slot at token position {position}: "
                       f"{a!r} vs {b!r}",
                reason="cross_arm_divergence")
    return GateResult(
        name="token_diff", passed=True,
        detail=f"skeletons identical across arms {sorted(skeletons)} "
               f"(none arm slot empty)")


def e2e_loop_gate(ctx: dict) -> GateResult:
    """Store a sample recap through the pipeline adapter, retrieve it, and
    construct the probe prompt; a miss anywhere fails (prerun-gates spec)."""
    if "adapter" not in ctx:
        raise NotRunnable("e2e_loop_gate: no pipeline adapter provided")
    for key in ("config_path", "sample_recap"):
        if key not in ctx:
            raise NotRunnable(f"e2e_loop_gate: missing ctx['{key}']")
    world = config_mod.load(ctx["config_path"])
    adapter = ctx["adapter"]
    recap = ctx["sample_recap"]
    session_id = "gate-e2e-sample"

    adapter.store(session_id, recap)
    question = world.facts[0].question
    retrieved = adapter.retrieve(session_id, question)
    if retrieved is None or recap not in retrieved:
        return GateResult(
            name="e2e_loop", passed=False,
            detail="stored recap was not surfaced by retrieval",
            reason="retrieval_miss")
    try:
        prompt = probe.build_probe_prompt(retrieved, question)
    except Exception as e:
        return GateResult(name="e2e_loop", passed=False,
                          detail=f"probe construction failed: {e}",
                          reason="probe_construction")
    if not prompt.endswith(probe.ANSWER_CUE):
        return GateResult(name="e2e_loop", passed=False,
                          detail="constructed prompt lacks answer cue",
                          reason="probe_construction")
    return GateResult(name="e2e_loop", passed=True,
                      detail="store, retrieve, probe-construct roundtrip ok")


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
