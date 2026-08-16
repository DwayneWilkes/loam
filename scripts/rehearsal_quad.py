#!/usr/bin/env python3
"""Rehearsal quad (Task 7.4): one real end-to-end quad against a live endpoint.

Runs: enacted session -> exports -> observed/briefed materials sessions ->
none arm -> ITT probe phase for all four arms -> mechanical scoring.
Emits rehearsal_report.json. Failure = any stage cannot run, or enacted parse
rate < 0.8 (design v1 review: the single measurement that collapses the
schedule uncertainty).

Usage:
  python3 rehearsal_quad.py --world <world.toml> --frozen <frozen_dir> \
      --endpoint http://localhost:11434 --model mistral:7b --out <dir> \
      [--seed 11] [--max-turns 25] [--num-predict 250]
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from loam import cohort, config, probe  # noqa: E402
from loam.adapters import (ConversationSubject, RetryingSubject,  # noqa: E402
                           http_ollama_chat_send, http_ollama_send)
from loam.engine import MaterialsSession, Session  # noqa: E402
from loam.exporters import (export_answer_key, export_fact_list,  # noqa: E402
                            export_probe_set, export_transcript, score)
from loam.log import read_events  # noqa: E402
from loam.mnemosyne_adapter import MnemosyneFileAdapter  # noqa: E402
from loam.status import Status  # noqa: E402


def make_session_subject(endpoint, model, num_predict, system_prompt,
                         num_ctx):
    """One conversational instance: frame as system prompt, history kept.

    timeout 1800s and explicit num_ctx: MTH runs several CPU-bound models
    concurrently (round-4 finding) — turns take minutes, and the server's
    4096 default context would truncate the system prompt out of frame.
    """
    send = http_ollama_chat_send(endpoint, model, timeout_seconds=1800.0,
                                 num_predict=num_predict, num_ctx=num_ctx)
    convo = ConversationSubject(send, system_prompt=system_prompt)
    return RetryingSubject(convo, retries=2, backoff_seconds=3)


def make_probe_subject(endpoint, model, num_predict):
    """Stateless: probes run in fresh contexts by design (prereg 4.5)."""
    send = http_ollama_send(endpoint, model, timeout_seconds=600.0,
                            num_predict=num_predict)
    return RetryingSubject(send, retries=2, backoff_seconds=3)


def recap_from_log(log_path):
    for e in read_events(log_path):
        if e["type"] == "recap":
            return e["data"]["stored_text"]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--world", required=True)
    ap.add_argument("--frozen", required=True)
    ap.add_argument("--endpoint", default="http://localhost:11434")
    ap.add_argument("--model", default="mistral:7b")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--max-turns", type=int, default=25)
    ap.add_argument("--num-predict", type=int, default=250)
    ap.add_argument("--num-ctx", type=int, default=8192)
    ap.add_argument("--probe-m", type=int, default=6)
    args = ap.parse_args()

    out = Path(args.out)
    logs = out / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    world = config.load(args.world)
    frozen = Path(args.frozen)
    report = {"model": args.model, "seed": args.seed, "stages": {},
              "started_at": time.time()}

    def subject_factory():
        return make_session_subject(args.endpoint, args.model,
                                    args.num_predict,
                                    world.world.frame_text,
                                    args.num_ctx)

    # ---- Stage 1: enacted session (redraw on decline, max 3) -----------
    t0 = time.time()
    enacted_status = None
    enacted_log = None
    for attempt in range(3):
        session_id = f"reh-enacted-{args.seed}-{attempt}"
        enacted_log = logs / f"{session_id}.jsonl"
        s = Session(world=world, seed=args.seed + attempt, arm="enacted",
                    subject=subject_factory(), monitor=None,
                    frozen_dir=frozen, log_path=enacted_log,
                    session_id=session_id)
        consent = s.run_consent_phase()
        if consent.status is not None:
            enacted_status = s._finish(consent.status)
            continue
        enacted_status = s.run_world_phase(max_turns=args.max_turns)
        if enacted_status is None:
            enacted_status = Status.TURN_CAPPED
        s.run_recap_phase(enacted_status)
        break
    report["stages"]["enacted"] = {
        "status": enacted_status.value, "log": enacted_log.name,
        "seconds": round(time.time() - t0, 1)}
    # Task 7.4's bar is "any stage cannot run or parse rate < 80%", not
    # critical-path completion: the real experiment scores partial exposure
    # under ITT, so a turn-capped session is analyzable data and the later
    # stages must still exercise (round-4b finding: a 7B stand-in tours the
    # world but doesn't solve the say-puzzle in 30 turns; only a DECLINED
    # session has nothing to yoke). Completion is reported, not required.
    if enacted_status is Status.DECLINED:
        report["verdict"] = "FAIL: enacted session declined (nothing to yoke)"
        (out / "rehearsal_report.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
        sys.exit(1)
    report["enacted_completed"] = enacted_status is Status.COMPLETED

    # ---- Stage 2: exports ---------------------------------------------
    t0 = time.time()
    t_path = export_transcript(enacted_log, args.world, out, frozen_dir=frozen)
    f_path = export_fact_list(enacted_log, args.world, out,
                              export_seed=args.seed)
    k_path = export_answer_key(enacted_log, args.world, out)
    p_path = export_probe_set(enacted_log, args.world, out,
                              m=args.probe_m, export_seed=args.seed)
    report["stages"]["exports"] = {"seconds": round(time.time() - t0, 1)}

    # ---- Stage 3: materials + none sessions ---------------------------
    arm_logs = {"enacted": enacted_log}
    materials = {"observed": t_path, "briefed": f_path, "none": None}
    for arm, material in materials.items():
        t0 = time.time()
        session_id = f"reh-{arm}-{args.seed}"
        log_path = logs / f"{session_id}.jsonl"
        ms = MaterialsSession(world=world, seed=args.seed, arm=arm,
                              subject=subject_factory(), monitor=None,
                              frozen_dir=frozen, log_path=log_path,
                              session_id=session_id, material_path=material)
        status = ms.run()
        arm_logs[arm] = log_path
        report["stages"][arm] = {"status": status.value,
                                 "seconds": round(time.time() - t0, 1)}

    # ---- Stage 4: store recaps, ITT probe phase ------------------------
    adapter = MnemosyneFileAdapter(out / "memories.json", entity="rehearsal")
    for arm in ("enacted", "observed", "briefed"):
        recap = recap_from_log(arm_logs[arm])
        if recap:
            adapter.store(f"reh-{arm}", recap)

    key = json.loads(Path(k_path).read_text())
    probe_set = json.loads(Path(p_path).read_text())
    probe_ids = [item["fact_id"] for item in probe_set["items"]["primary"]]
    key_by_id = {item["fact_id"]: item for item in key["items"]}

    t0 = time.time()
    recall = {}
    probe_subject = make_probe_subject(args.endpoint, args.model,
                                       args.num_predict)
    for arm in ("enacted", "observed", "briefed", "none"):
        artifact = adapter.retrieve(f"reh-{arm}", "") if arm != "none" else None
        hits = 0
        answers = []
        for fid in probe_ids:
            entry = key_by_id[fid]
            prompt = probe.build_probe_prompt(artifact, entry["question"])
            answer = probe_subject(prompt)
            ok = score(answer, entry)
            hits += int(ok)
            answers.append({"fact": fid, "correct": ok,
                            "answer": answer[:160]})
        recall[arm] = {"accuracy": round(hits / len(probe_ids), 3),
                       "n": len(probe_ids), "answers": answers}
    report["stages"]["probes"] = {"seconds": round(time.time() - t0, 1)}
    report["recall"] = {a: {"accuracy": r["accuracy"], "n": r["n"]}
                        for a, r in recall.items()}
    (out / "probe_answers.json").write_text(json.dumps(recall, indent=2))

    # ---- Stage 5: parse-rate + verdict ---------------------------------
    summary = cohort.summarize(logs)
    enacted_arm = summary.arms.get("enacted")
    turns = enacted_arm.turns or 1
    failures = enacted_arm.parser_failures
    parse_rate = turns / (turns + failures)
    report["parse_rate"] = round(parse_rate, 3)
    report["parser_failures"] = failures
    report["turns"] = turns

    ok = parse_rate >= 0.8
    if ok:
        note = "" if report.get("enacted_completed") else \
            " (enacted turn_capped; ITT partial-exposure data)"
        report["verdict"] = f"PASS{note}"
    else:
        report["verdict"] = f"FAIL: parse rate {parse_rate:.2f}"
    (out / "rehearsal_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items()
                      if k != "stages"} | {"stages": report["stages"]},
                     indent=2))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
