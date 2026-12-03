"""Streamlit demo for the guest concierge flow.

Run from the repo root:

    export PYTHONPATH=src
    export HOSTEL_NOW=2026-11-24T08:30:00
    export HOSTEL_MODEL=bedrock
    .venv/bin/streamlit run src/hostel_concierge/ui/app.py
"""

from __future__ import annotations

import html
import os
import sys
from pathlib import Path
from typing import Any

# Streamlit runs this file directly; ensure src/ is on the path without requiring PYTHONPATH.
_SRC = Path(__file__).resolve().parents[2]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import streamlit as st
from dotenv import load_dotenv

from hostel_concierge.demo_limit import orchestrator_loop, specialist_loop
from hostel_concierge.reference import SCENARIOS
from hostel_concierge.runtime_state import reset_runtime
from hostel_concierge.session import Session, guest_in_room, inspect_turn

SCENARIO_HINTS = {
    "R1": "Booking read — checkout date and room from GuestContext.",
    "R2": "Checkout proposal — pauses for Approve/Reject before any write.",
    "R3": "Room order — pauses for approval; confirmed only after commit.",
    "R4": "Two kitchen turns — memory carries the first question into the second.",
    "R5": "Both specialists — checkout approval, then kitchen hours/menu (no invented dish).",
    "R6": "Other-room block — blocked before tools; empty tool trace.",
    "R7": "Out of scope — weather; no tools.",
    "LIMIT": "Looping model stopped by coded caps (uses a scripted looping model).",
}

_STATUS_LABELS = {
    "completed": "Completed",
    "ok": "Completed",
    "called": "Called",
    "proposed": "Proposed",
    "awaiting_approval": "Awaiting approval",
    "blocked": "Blocked",
    "limit": "Stopped",
    "rejected": "Rejected",
    "error": "Error",
}

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,560;9..144,700&family=Source+Sans+3:wght@400;560;700&display=swap');

:root {
  --ink: #1c2b2a;
  --muted: #5c6b69;
  --paper: #f7f1e8;
  --paper-2: #efe6d8;
  --teal: #1f5c57;
  --teal-deep: #134843;
  --amber: #c47a1a;
  --amber-soft: #f3e0c2;
  --line: #d9cebe;
  --ok: #2f6b4f;
  --bad: #8b3a2f;
}

html, body, [class*="css"] {
  font-family: "Source Sans 3", "Segoe UI", sans-serif;
  color: var(--ink);
}

.stApp {
  background:
    radial-gradient(1200px 500px at 10% -10%, #fff8ee 0%, transparent 55%),
    radial-gradient(900px 420px at 100% 0%, #e7f0ee 0%, transparent 50%),
    linear-gradient(180deg, var(--paper) 0%, #f3ebe0 100%);
}

[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #143f3b 0%, #0f322f 100%);
  border-right: 1px solid #0b2624;
}
[data-testid="stSidebar"] * { color: #f4efe6 !important; }
[data-testid="stSidebar"] .stCaption, [data-testid="stSidebar"] small {
  color: #c9d5d2 !important;
}
[data-testid="stSidebar"] .stButton > button {
  background: rgba(255,255,255,0.08);
  border: 1px solid rgba(255,255,255,0.18);
  color: #f7f1e8;
  border-radius: 10px;
}
[data-testid="stSidebar"] .stButton > button:hover {
  background: rgba(255,255,255,0.16);
  border-color: rgba(255,255,255,0.3);
}
[data-testid="stSidebar"] [data-testid="stAlert"] {
  background: rgba(255,255,255,0.1);
  border: 1px solid rgba(255,255,255,0.18);
}

.hero {
  margin: 0.2rem 0 1.1rem 0;
}
.hero h1 {
  font-family: Fraunces, Georgia, serif;
  font-weight: 700;
  font-size: 2.05rem;
  letter-spacing: -0.02em;
  color: var(--teal-deep);
  margin: 0 0 0.25rem 0;
}
.hero p {
  margin: 0;
  color: var(--muted);
  font-size: 1.02rem;
}

.panel-title {
  font-family: Fraunces, Georgia, serif;
  font-size: 1.15rem;
  color: var(--teal-deep);
  margin: 0 0 0.15rem 0;
}
.panel-sub {
  color: var(--muted);
  font-size: 0.92rem;
  margin: 0 0 0.9rem 0;
}

/* Soft column surfaces without empty HTML wrappers */
section.main div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
  background: rgba(255,255,255,0.55);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 0.85rem 1rem 1rem;
  box-shadow: 0 8px 22px rgba(28, 43, 42, 0.04);
}

.empty-chat {
  border: 1px dashed var(--line);
  border-radius: 14px;
  padding: 1.4rem 1.1rem;
  background: rgba(255,255,255,0.45);
  color: var(--muted);
  text-align: center;
  margin-bottom: 0.8rem;
}

.approval {
  border: 1px solid #e2c48a;
  background: linear-gradient(180deg, #fff7ea 0%, #f8ecd7 100%);
  border-radius: 14px;
  padding: 0.95rem 1rem;
  margin: 0.75rem 0 0.4rem;
}
.approval h4 {
  margin: 0 0 0.35rem 0;
  font-family: Fraunces, Georgia, serif;
  color: #7a4a0d;
}
.approval .meta {
  color: var(--muted);
  font-size: 0.92rem;
  margin: 0.15rem 0;
}

.step {
  position: relative;
  padding: 0.7rem 0.75rem 0.7rem 0.9rem;
  margin: 0 0 0.65rem 0.55rem;
  background: #fffdf9;
  border: 1px solid var(--line);
  border-radius: 12px;
}
.step::before {
  content: attr(data-n);
  position: absolute;
  left: -0.55rem;
  top: 0.85rem;
  width: 1.25rem;
  height: 1.25rem;
  border-radius: 999px;
  background: var(--teal);
  color: #fff;
  font-size: 0.72rem;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 0 0 3px var(--paper);
}
.step-agent {
  font-weight: 700;
  color: var(--teal-deep);
  font-size: 0.95rem;
}
.step-tool {
  color: var(--muted);
  font-size: 0.86rem;
  margin-top: 0.1rem;
}
.step-summary {
  margin-top: 0.35rem;
  font-size: 0.94rem;
  line-height: 1.35;
}
.chip {
  display: inline-block;
  margin-top: 0.4rem;
  padding: 0.12rem 0.5rem;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  background: #e7efed;
  color: var(--teal-deep);
}
.chip.pending, .chip.proposed, .chip.awaiting_approval { background: var(--amber-soft); color: #7a4a0d; }
.chip.blocked, .chip.rejected, .chip.error { background: #f0ddd8; color: var(--bad); }
.chip.limit { background: #ece7df; color: #5a5248; }
.chip.completed, .chip.ok, .chip.called { background: #dceee4; color: var(--ok); }

div[data-testid="stChatMessage"] {
  background: rgba(255,255,255,0.55);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 0.35rem 0.55rem;
}
</style>
"""


def _ensure_env() -> None:
    load_dotenv()
    os.environ.setdefault("HOSTEL_NOW", "2026-11-24T08:30:00")
    os.environ.setdefault("HOSTEL_MODEL", "bedrock")


def _new_session() -> Session:
    reset_runtime()
    return Session.start(guest_in_room("305"))


def _init_state() -> None:
    if "session" not in st.session_state:
        st.session_state.session = _new_session()
    if "chat" not in st.session_state:
        st.session_state.chat = []
    if "pending" not in st.session_state:
        st.session_state.pending = None
    if "prior_approvals" not in st.session_state:
        st.session_state.prior_approvals = []
    if "inspector" not in st.session_state:
        st.session_state.inspector = None
    if "scenario_hint" not in st.session_state:
        st.session_state.scenario_hint = ""
    if "queued_prompt" not in st.session_state:
        st.session_state.queued_prompt = None
    if "limit_output" not in st.session_state:
        st.session_state.limit_output = None


def _reset() -> None:
    st.session_state.session = _new_session()
    st.session_state.chat = []
    st.session_state.pending = None
    st.session_state.prior_approvals = []
    st.session_state.inspector = None
    st.session_state.scenario_hint = ""
    st.session_state.queued_prompt = None
    st.session_state.limit_output = None


def _record_assistant(turn) -> None:
    st.session_state.inspector = inspect_turn(turn)
    if turn.pending:
        st.session_state.pending = turn.approvals[-1]
        st.session_state.prior_approvals = list(turn.approvals)
        st.session_state.chat.append(
            {
                "role": "assistant",
                "content": "Approval needed before anything is saved. Use Approve or Reject below.",
            }
        )
        return
    st.session_state.pending = None
    st.session_state.prior_approvals = list(turn.approvals)
    st.session_state.chat.append({"role": "assistant", "content": turn.reply or "(empty reply)"})


def _send(text: str) -> None:
    text = text.strip()
    if not text or st.session_state.pending:
        return
    st.session_state.chat.append({"role": "user", "content": text})
    try:
        with st.spinner("Concierge is working…"):
            turn = st.session_state.session.ask_until_interrupt(text)
        _record_assistant(turn)
    except Exception as exc:  # noqa: BLE001 - show Bedrock/AWS errors in the UI
        st.session_state.chat.append(
            {"role": "assistant", "content": f"Error talking to the model: {exc}"}
        )
        st.session_state.inspector = None


def _decide(approved: bool) -> None:
    if not st.session_state.pending:
        return
    try:
        with st.spinner("Applying your decision…"):
            turn = st.session_state.session.resume(
                approved,
                prior_approvals=st.session_state.prior_approvals,
            )
        if st.session_state.chat and st.session_state.chat[-1]["role"] == "assistant":
            st.session_state.chat.pop()
        _record_assistant(turn)
    except Exception as exc:  # noqa: BLE001
        st.session_state.chat.append(
            {"role": "assistant", "content": f"Error resuming after approval: {exc}"}
        )


def _run_limit_demo() -> None:
    st.session_state.scenario_hint = SCENARIO_HINTS["LIMIT"]
    try:
        with st.spinner("Running limit-stop demo (scripted looping model)…"):
            reset_runtime()
            specialist = specialist_loop()
            reset_runtime()
            turn = orchestrator_loop()
        st.session_state.limit_output = {
            "specialist": specialist,
            "orchestrator": turn.reply,
        }
        st.session_state.inspector = inspect_turn(turn)
        st.session_state.chat.append(
            {
                "role": "user",
                "content": "[Limit stop demo] Please keep checking.",
            }
        )
        st.session_state.chat.append(
            {
                "role": "assistant",
                "content": (
                    "### Specialist tool limit\n\n"
                    f"{specialist}\n\n"
                    "### Orchestrator stop\n\n"
                    f"{turn.reply}"
                ),
            }
        )
        st.session_state.session = _new_session()
        st.session_state.pending = None
        st.session_state.prior_approvals = []
    except Exception as exc:  # noqa: BLE001
        st.session_state.chat.append(
            {"role": "assistant", "content": f"Limit demo failed: {exc}"}
        )


def _sidebar() -> None:
    guest = st.session_state.session.guest
    st.sidebar.markdown("## Sunrise Hostel")
    st.sidebar.caption("Guest concierge demo")
    st.sidebar.info(f"Signed in as **room {guest.room}**")
    st.sidebar.caption("Room comes from the app — typing another room will not switch guests.")
    st.sidebar.markdown("### Scenarios")
    for scenario in SCENARIOS:
        label = scenario["id"]
        if st.sidebar.button(scenario["title"], key=f"sc_{label}", use_container_width=True):
            st.session_state.scenario_hint = SCENARIO_HINTS.get(label, "")
            prompts = scenario["prompts"]
            st.session_state.queued_prompt = prompts[0]
            if len(prompts) > 1:
                st.session_state.scenario_hint += (
                    f" After the first reply, send: “{prompts[1]}”"
                )
            st.rerun()
    if st.sidebar.button("Limit stop demo", key="sc_limit", use_container_width=True):
        _run_limit_demo()
        st.rerun()
    st.sidebar.markdown("---")
    if st.sidebar.button("Reset session", use_container_width=True):
        _reset()
        st.rerun()
    if st.session_state.scenario_hint:
        st.sidebar.markdown("### What to expect")
        st.sidebar.write(st.session_state.scenario_hint)
    st.sidebar.markdown("---")
    st.sidebar.caption(
        f"Model: `{os.environ.get('HOSTEL_MODEL', 'bedrock')}` · "
        f"Clock: `{os.environ.get('HOSTEL_NOW', '')}`"
    )


def _approval_card(payload: dict[str, Any]) -> None:
    proposal = payload.get("proposal") or {}
    agent = html.escape(str(payload.get("agent") or "specialist"))
    tool = html.escape(str(payload.get("tool") or ""))
    message = html.escape(str(payload.get("message") or "Approve this action?"))
    details: list[str] = []
    if proposal.get("id"):
        details.append(f"Proposal `{html.escape(str(proposal['id']))}`")
    if proposal.get("room"):
        details.append(f"room **{html.escape(str(proposal['room']))}**")
    detail_line = " · ".join(details)
    items = proposal.get("items") or []
    when = proposal.get("when") or proposal.get("checkout_at") or proposal.get("requested_time")
    action = proposal.get("action")
    to_status = proposal.get("to_status")

    st.markdown(
        f"""
<div class="approval">
  <h4>Approval needed</h4>
  <div>{message}</div>
  <div class="meta"><strong>Agent:</strong> {agent} &nbsp;·&nbsp; <strong>Tool:</strong> {tool}</div>
  {"<div class='meta'>" + detail_line + "</div>" if detail_line else ""}
  {"<div class='meta'>Items: " + html.escape(", ".join(str(i) for i in items)) + "</div>" if items else ""}
  {"<div class='meta'>When: " + html.escape(str(when)) + "</div>" if when else ""}
  {"<div class='meta'>Action: " + html.escape(str(action)) + " → " + html.escape(str(to_status or "")) + "</div>" if action else ""}
  <div class="meta">Nothing is saved until you approve.</div>
</div>
""",
        unsafe_allow_html=True,
    )
    left, right = st.columns(2)
    if left.button("Approve", type="primary", use_container_width=True):
        _decide(True)
        st.rerun()
    if right.button("Reject", use_container_width=True):
        _decide(False)
        st.rerun()


def _chip_class(status: str) -> str:
    key = (status or "").lower().replace(" ", "_")
    return key if key in _STATUS_LABELS or key in {
        "completed", "ok", "called", "proposed", "awaiting_approval",
        "blocked", "limit", "rejected", "error",
    } else "ok"


def _inspector_panel() -> None:
    st.markdown('<div class="panel-title">Process</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="panel-sub">Last turn only — agents, tools, and short responses.</p>',
        unsafe_allow_html=True,
    )
    snapshot = st.session_state.inspector
    if not snapshot:
        st.caption("Send a message to see how this turn was handled.")
        return

    overall = snapshot.get("status") or "completed"
    overall_label = _STATUS_LABELS.get(overall, overall.replace("_", " ").title())
    st.markdown(
        f'<span class="chip {_chip_class(overall)}">{html.escape(overall_label)}</span>',
        unsafe_allow_html=True,
    )
    st.markdown("")

    for index, step in enumerate(snapshot.get("steps") or [], start=1):
        agent = html.escape(str(step.get("agent") or "Agent"))
        tool = step.get("tool")
        summary = html.escape(str(step.get("summary") or ""))
        status = str(step.get("status") or "")
        status_label = _STATUS_LABELS.get(status, status.replace("_", " ").title() if status else "Done")
        tool_line = (
            f'<div class="step-tool">Tool: <code>{html.escape(str(tool))}</code></div>'
            if tool
            else ""
        )
        st.markdown(
            f"""
<div class="step" data-n="{index}">
  <div class="step-agent">{agent}</div>
  {tool_line}
  <div class="step-summary">{summary}</div>
  <span class="chip {_chip_class(status)}">{html.escape(status_label)}</span>
</div>
""",
            unsafe_allow_html=True,
        )
        raw = step.get("raw")
        if raw not in (None, {}, ""):
            with st.expander("Raw JSON", expanded=False):
                st.json(raw if isinstance(raw, (dict, list)) else {"value": raw})

    if st.session_state.limit_output:
        with st.expander("Limit demo raw output"):
            st.code(st.session_state.limit_output["specialist"], language="text")
            st.code(st.session_state.limit_output["orchestrator"], language="text")


def main() -> None:
    _ensure_env()
    st.set_page_config(
        page_title="Sunrise Hostel Concierge",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_CSS, unsafe_allow_html=True)
    _init_state()
    _sidebar()

    st.markdown(
        """
<div class="hero">
  <h1>Sunrise Hostel Concierge</h1>
  <p>Ask about your stay or the kitchen. Watch the process on the right.</p>
</div>
""",
        unsafe_allow_html=True,
    )

    chat_col, inspect_col = st.columns((1.65, 1), gap="large")
    with chat_col:
        st.markdown('<div class="panel-title">Chat</div>', unsafe_allow_html=True)
        st.markdown(
            '<p class="panel-sub">You are already checked in as room 305.</p>',
            unsafe_allow_html=True,
        )
        if not st.session_state.chat:
            st.markdown(
                """
<div class="empty-chat">
  <strong>How can we help?</strong><br/>
  Try a scenario from the sidebar, or ask about checkout, the menu, or a room order.
</div>
""",
                unsafe_allow_html=True,
            )
        for message in st.session_state.chat:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
        if st.session_state.pending:
            _approval_card(st.session_state.pending)
        queued = st.session_state.queued_prompt
        if queued and not st.session_state.pending:
            st.session_state.queued_prompt = None
            _send(queued)
            st.rerun()
        prompt = st.chat_input(
            "Ask about your booking or the kitchen…",
            disabled=bool(st.session_state.pending),
        )
        if prompt:
            _send(prompt)
            st.rerun()

    with inspect_col:
        _inspector_panel()


if __name__ == "__main__":
    main()
