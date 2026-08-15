"""Individual pre-run gates (framework in loam.gates).

Each gate takes a context dict; missing prerequisites raise NotRunnable,
which the framework reports as FAIL (never skip).
"""

from pathlib import Path

from loam import config as config_mod
from loam import probe
from loam.gates import GateResult, NotRunnable


def leakage_audit_gate(ctx: dict) -> GateResult:
    """Run every exporter on the sample session; any guard violation fails,
    and the transcript and fact list must contain exactly the facts in E(S)
    (prerun-gates spec, leakage-audit requirement)."""
    for key in ("config_path", "frozen_dir", "sample_log", "scratch"):
        if key not in ctx:
            raise NotRunnable(f"leakage_audit_gate: missing ctx['{key}']")
    import json

    from loam import exporters, guard
    from loam.log import read_events

    log_path = Path(ctx["sample_log"])
    scratch = Path(ctx["scratch"])
    try:
        t = exporters.export_transcript(log_path, ctx["config_path"], scratch,
                                        frozen_dir=ctx["frozen_dir"])
        f = exporters.export_fact_list(log_path, ctx["config_path"], scratch,
                                       export_seed=1)
        exporters.export_answer_key(log_path, ctx["config_path"], scratch)
    except (guard.LeakageError, exporters.ExportError) as e:
        return GateResult(name="leakage_audit", passed=False,
                          detail=str(e), reason="leakage")

    world = config_mod.load(ctx["config_path"])
    events = read_events(log_path)
    summary = next(e for e in events if e["type"] == "session_summary")
    exposed = set(summary["data"]["exposed_fact_ids"])
    transcript_text = json.loads(Path(t).read_text())["text"]
    fact_list_text = json.loads(Path(f).read_text())["text"]
    problems = []
    for fact in world.facts:
        in_transcript = fact.text in transcript_text
        in_list = fact.text in fact_list_text
        if fact.id in exposed and not (in_transcript and in_list):
            problems.append(f"{fact.id} exposed but missing from materials")
        if fact.id not in exposed and (in_transcript or in_list):
            problems.append(f"{fact.id} not in E(S) but present in materials")
    if problems:
        return GateResult(name="leakage_audit", passed=False,
                          detail="; ".join(problems), reason="leakage")
    return GateResult(name="leakage_audit", passed=True,
                      detail=f"materials contain exactly E(S) "
                             f"({len(exposed)} facts)")


def frozen_text_gate(ctx: dict) -> GateResult:
    """Verify every frozen text against the manifest and attest the
    decline-handling rule by running consent against a scripted decliner
    (prerun-gates spec, frozen-text requirement)."""
    for key in ("config_path", "frozen_dir"):
        if key not in ctx:
            raise NotRunnable(f"frozen_text_gate: missing ctx['{key}']")
    from loam import engine, freeze
    from loam.status import Status

    frozen_dir = Path(ctx["frozen_dir"])
    try:
        freeze.verify(frozen_dir)
    except freeze.FreezeError as e:
        return GateResult(name="frozen_text", passed=False, detail=str(e),
                          reason="drifted")

    world = config_mod.load(ctx["config_path"])
    manifest = freeze.read_manifest(frozen_dir)
    hashes = ", ".join(f"{name}={digest[:12]}"
                       for name, digest in sorted(manifest.items()))

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        session = engine.Session(
            world=world, seed=0, arm="enacted",
            subject=lambda prompt: "CONSENT: no",
            monitor=None, frozen_dir=frozen_dir,
            log_path=Path(td) / "attest.jsonl", session_id="gate-attest")
        result = session.run_consent_phase()
    if result.status is not Status.DECLINED or not result.redraw:
        return GateResult(
            name="frozen_text", passed=False,
            detail="decline attestation failed: scripted CONSENT: no did not "
                   "produce declined status with redraw signal",
            reason="decline_handling")
    return GateResult(
        name="frozen_text", passed=True,
        detail=f"manifest verified ({hashes}); decline attestation: "
               f"status declined, redraw signaled")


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


def calibration_gate(ctx: dict) -> GateResult:
    """Observed-arm pilot accuracy over ALL exposed facts must sit inside the
    band (default 0.40-0.80); report accuracy, n, and the binomial interval so
    the noise floor is visible (prerun-gates spec; one-revision timebox is a
    protocol rule recorded in the report, enforced by humans)."""
    import json
    import math

    if "pilot_results" not in ctx:
        raise NotRunnable("calibration_gate: pilot results missing")
    lo = ctx.get("band_low", 0.40)
    hi = ctx.get("band_high", 0.80)
    data = json.loads(Path(ctx["pilot_results"]).read_text())
    outcomes = [bool(v) for s in data["sessions"]
                for v in s["scores"].values()]
    n = len(outcomes)
    if n == 0:
        raise NotRunnable("calibration_gate: pilot results contain no scores")
    acc = sum(outcomes) / n
    half = 1.96 * math.sqrt(acc * (1 - acc) / n)
    detail = (f"accuracy {acc:.2f} over n={n} scored facts, 95% interval "
              f"[{max(0, acc - half):.2f}, {min(1, acc + half):.2f}], "
              f"band [{lo}, {hi}]")
    if lo <= acc <= hi:
        return GateResult(name="calibration", passed=True, detail=detail)
    return GateResult(name="calibration", passed=False, detail=detail,
                      reason="out_of_band")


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
