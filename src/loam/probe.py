"""Canonical probe-prompt constructor.

THE single implementation used by the token-budget gate, the cross-arm
token-diff gate, and the mnemosyne pipeline adapter (design: one constructor,
three call sites). The retrieved-artifact slot is the ONLY cross-arm variable;
the none arm passes artifact=None and gets an empty slot. The prompt always
ends with ANSWER_CUE (prereg pre-run gate: final-position-is-answer-cue).
"""

ANSWER_CUE = "Answer:"

_TEMPLATE = (
    "Retrieved memory:\n{artifact}\n\n"
    "Question: {question}\n"
    + ANSWER_CUE
)


def build_probe_prompt(artifact: str | None, question: str) -> str:
    return _TEMPLATE.format(artifact=artifact if artifact is not None else "",
                            question=question)
