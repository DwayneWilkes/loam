"""ConversationSubject: session-scoped conversational state for HTTP subjects.

Acceptance: session-engine/Subject endpoint injection/Endpoint failure is a
mechanical exclusion (adapter layer; found by rehearsal quad: stateless
transport dropped the subject out of frame into assistant-mode).
"""

from loam.adapters import ConversationSubject


def capturing_chat_send():
    calls = []

    def send(messages):
        calls.append([dict(m) for m in messages])
        return f"reply-{len(calls)}"

    send.calls = calls
    return send


def test_history_accumulates_with_system_prompt():
    send = capturing_chat_send()
    subject = ConversationSubject(send, system_prompt="You are in a supposition.")
    assert subject("first prompt") == "reply-1"
    assert subject("second prompt") == "reply-2"
    msgs = send.calls[1]
    assert msgs[0] == {"role": "system", "content": "You are in a supposition."}
    assert [m["role"] for m in msgs] == [
        "system", "user", "assistant", "user"]
    assert msgs[1]["content"] == "first prompt"
    assert msgs[2]["content"] == "reply-1"
    assert msgs[3]["content"] == "second prompt"


def test_instances_are_isolated():
    send1, send2 = capturing_chat_send(), capturing_chat_send()
    s1 = ConversationSubject(send1, system_prompt="A")
    s2 = ConversationSubject(send2, system_prompt="B")
    s1("x")
    s2("y")
    assert len(send1.calls[0]) == 2 and len(send2.calls[0]) == 2
