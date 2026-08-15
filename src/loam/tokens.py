"""Token-line extraction shared by consent (CONSENT:) and commands (COMMAND:).

The format contract: the subject ends a reply with a single line
'<KEY>: <value>'. Prose above or below is free-form and preserved verbatim by
callers; extraction only reads, never rewrites.
"""

import re


def extract_token_line(reply: str, key: str) -> str | None:
    """Return the value of the last '<KEY>: value' line, or None."""
    # Token may appear mid-line ("Right. COMMAND: look"): chat models do
    # this constantly, and accepting it is deterministic forgiveness.
    pattern = re.compile(rf"{re.escape(key)}\s*:\s*(.+?)\s*$",
                        re.IGNORECASE | re.MULTILINE)
    matches = pattern.findall(reply)
    return matches[-1] if matches else None
