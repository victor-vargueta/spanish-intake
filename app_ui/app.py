"""Step 23b: Streamlit front end for the Spanish intake assistant.

Run from the repo root:  streamlit run app_ui\\app.py
Replay mode needs no key or network. Live mode and the judge button make model calls.
The frozen code in src\\ is imported, never copied or edited.
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ui_helpers import (  # noqa: E402  (ui_helpers puts src on sys.path)
    REPO, changed_fields, fields_visible_at, first_red_flag_turn, first_supported_turn,
    patient_texts, status_label, transcript_until,
)
import redflags  # noqa: E402
from redflags import MESSAGES, find_red_flag, log_red_flag  # noqa: E402
from schema import Finding, IntakeNote, Status  # noqa: E402
from clinician_view import FIELD_LABELS, display_value  # noqa: E402
from interview import fallback_question, pick_next_field  # noqa: E402
from run_interview import CLOSING, FAILURE_MESSAGE, GREETING, MAX_TURNS, QUIT_WORD  # noqa: E402
import model_call  # noqa: E402
from model_call import ReplyError  # noqa: E402
from judge import JudgeFailed, check_models_differ, judge_note  # noqa: E402

RUNS = REPO / "runs"
ENV_PATH = REPO / ".env"
SIM_BATCH = RUNS / "sim_batch.jsonl"
UI_JUDGE_LOG = RUNS / "ui_judge_log.jsonl"
DAMAGED_ITEM = REPO / "error_injection" / "items" / "item_004.json"
HEADER = "This tool does not diagnose. A clinician reviews every note."
REPLAY_CAPTION = ("Replay: the note at each turn is rebuilt from the final note by finding the first patient message "
                  "that supports each quote. The real note state per turn was not saved.")
NO_KEY_TEXT = "Could not reach the model. Check that .env has the API key and model names and that the network is up."
JUDGE_CAPTION = "The judge compares the note with what the patient said aloud. It cannot see facts the patient never said."
MD_SPECIAL ="\\`*_[]<>#|~$"


def escape_md(text):
    return "".join("\\" + ch if ch in MD_SPECIAL else ch for ch in text)


# Loading saved runs (read only)

def load_personas():
    rows = [json.loads(line) for line in SIM_BATCH.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["persona_id"]: row["interview_file"] for row in rows}


def load_record(path):
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    return record["transcript"], IntakeNote.model_validate(record["note"])


# Drawing

def render_chat(items):
    with st.container(height=520):
        for item in items:
            with st.chat_message("assistant" if item["role"] == "assistant" else "user"):
                st.markdown(escape_md(item["text"]))


def render_field(name, finding, changed, not_located=False):
    lines = []
    if changed:
        lines.append("NEW THIS TURN")
    lines.append("**" + FIELD_LABELS.get(name, name) + "**: " + status_label(finding.status))
    if finding.value is not None:
        lines.append(escape_md(str(display_value(name, finding))))
    if finding.evidence_quote:
        lines.append("*" + escape_md(finding.evidence_quote.strip()) + "*")
    body = "  \n".join(lines)
    if changed:
        st.info(body)
    else:
        st.markdown(body)
    if not_located:
        st.caption("(turn not located)")


def render_note_panel(rows, not_located=()):
    st.subheader("Intake note (English)")
    for name, finding, changed in rows:
        visible = finding.status != Status.not_asked
        render_field(name, finding, changed, visible and name in not_located)


# Judge button

def run_judge(transcript, note, source):
    """Exactly one judge_note call with the rubric prompt. Returns a dict for display; never raises."""
    load_dotenv(ENV_PATH)
    judge_model = os.environ.get("JUDGE_MODEL")
    try:
        check_models_differ(judge_model, os.environ.get("INTERVIEWER_MODEL"))
    except ValueError:
        return {"ok": False, "message": "The judge is not set up: JUDGE_MODEL and INTERVIEWER_MODEL must both be set in .env and differ."}
    try:
        result = judge_note(transcript, note, judge_model, prompt_name="rubric", log_path=UI_JUDGE_LOG)
    except JudgeFailed:
        write_judge_log({"event": "failed", "source": source, "error": "judge reply still invalid after 3 attempts"})
        return {"ok": False, "message": "The judge reply was not valid after 3 tries. Nothing was saved to the results files."}
    except Exception as e:  # missing key, network down, API error
        write_judge_log({"event": "failed", "source": source, "error": type(e).__name__})
        return {"ok": False, "message": NO_KEY_TEXT + " (" + type(e).__name__ + ")"}
    write_judge_log({
        "event": "result", "source": source, "prompt": "rubric", "judge_model": judge_model,
        "attempts": result["attempts"], "findings": result["findings"],
        "transcript": transcript, "note": note.model_dump(mode="json"),
    })
    shown = [{"field": f["field"], "kind": f["kind"], "quote": f["quote"]} for f in result["findings"]]
    return {"ok": True, "findings": shown}


def write_judge_log(entry):
    UI_JUDGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {"logged_at": datetime.now().isoformat(timespec="seconds"), **entry}
    with open(UI_JUDGE_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def judge_section(transcript, note, source, enabled):
    state_key = "judge_result:" + source
    if st.button("Check note with judge", disabled=not enabled, key="judge_button:" + source):
        st.session_state[state_key] = run_judge(transcript, note, source)
    result = st.session_state.get(state_key)
    if result is None:
        return
    if not result["ok"]:
        st.warning(result["message"])
    else:
        if not result["findings"]:
            st.success("The judge found no problems in this note.")
        else:
            st.table(result["findings"])
        st.caption(JUDGE_CAPTION)


# Live mode

def new_live_state():
    return {"note": IntakeNote(), "transcript": [{"role": "assistant", "text": GREETING}], "turn": 0,
            "ended": False, "end_reason": None, "red_flag": None, "changed": set(), "warning": None, "failure": False}


def live_submit():
    """One turn of the frozen loop in src\\run_interview.py, driven by one chat submit."""
    live = st.session_state.live
    live["warning"] = None
    patient_text = (st.session_state.get("live_input") or "").strip()
    if live["ended"] or not patient_text:
        return
    if patient_text.lower() == QUIT_WORD:
        live.update(ended=True, end_reason="patient_quit", changed=set())
        return
    turn = live["turn"] + 1
    transcript = live["transcript"] + [{"role": "patient", "text": patient_text}]
    note = live["note"]
    hit = find_red_flag(patient_text)
    if hit is not None:
        category, pattern = hit
        log_red_flag(category, pattern, patient_text, redflags.RED_FLAG_LOG_PATH)
        transcript.append({"role": "assistant", "text": MESSAGES[category]})
        new_note = note.model_copy(update={"red_flags": Finding(status=Status.stated, value=category, evidence_quote=patient_text)})
        live.update(transcript=transcript, note=new_note, turn=turn, ended=True, end_reason="red_flag",
                    red_flag=category, changed=changed_fields(note, new_note))
        return
    try:
        load_dotenv(ENV_PATH)
        new_note, question, _, _ = model_call.call_with_retry(note, transcript)
    except ReplyError:
        live.update(transcript=transcript, turn=turn, ended=True, end_reason="model_failed", failure=True, changed=set())
        return
    except Exception as e:  # missing key, network down, API error: keep state so the patient can resend
        live["warning"] = NO_KEY_TEXT + " (" + type(e).__name__ + ")"
        return
    if (not question or not question.strip()) and pick_next_field(new_note) is not None:
        question = fallback_question(new_note)
    live.update(note=new_note, turn=turn, changed=changed_fields(note, new_note))
    if pick_next_field(new_note) is None:
        end_reason = "complete"
    elif not question or not question.strip():
        end_reason = "no_question"
    elif turn == MAX_TURNS:
        end_reason = "max_turns"
    else:
        end_reason = None
    if end_reason is None:
        transcript.append({"role": "assistant", "text": question})
    else:
        transcript.append({"role": "assistant", "text": CLOSING})
        live.update(ended=True, end_reason=end_reason)
    live["transcript"] = transcript


def live_mode():
    if "live" not in st.session_state:
        st.session_state.live = new_live_state()
    if st.sidebar.button("Start new interview"):
        st.session_state.live = new_live_state()
        st.session_state.pop("judge_result:live", None)
    live = st.session_state.live
    st.caption("Live: one model call per answer. Type 'salir' to stop.")
    if live["red_flag"]:
        st.error(MESSAGES[live["red_flag"]])
    if live["warning"]:
        st.warning(live["warning"])
    left, right = st.columns(2)
    with left:
        render_chat(live["transcript"])
        if live["failure"]:
            st.warning(FAILURE_MESSAGE)
        if live["ended"]:
            st.success("Interview complete")
        st.chat_input("Escriba su respuesta", key="live_input", on_submit=live_submit, disabled=live["ended"])
    with right:
        rows = [(name, getattr(live["note"], name), name in live["changed"]) for name in IntakeNote.model_fields]
        render_note_panel(rows)
        judge_section(live["transcript"], live["note"], "live", enabled=live["ended"])


# Replay mode

def advance_replay():
    st.session_state.replay_turn += 1


def replay_mode():
    st.caption(REPLAY_CAPTION)
    personas = load_personas()
    damaged = st.sidebar.checkbox("Load damaged version (item_004)")
    persona_id = st.sidebar.selectbox("Persona", sorted(personas), disabled=damaged)
    if damaged:
        item = json.loads(DAMAGED_ITEM.read_text(encoding="utf-8"))
        transcript, note = item["transcript"], IntakeNote.model_validate(item["note"])
        source = "item_004"
        st.caption("Damaged version: item_004 from error_injection, built from " + item["source_run"]
                   + " with the allergies field dropped on purpose.")
    else:
        transcript, note = load_record(RUNS / personas[persona_id])
        source = persona_id
    if st.session_state.get("replay_source") != source:
        st.session_state.replay_source = source
        st.session_state.replay_turn = 0
    turn = st.session_state.replay_turn
    supports, not_located = first_supported_turn(note, transcript)
    flag = first_red_flag_turn(transcript)
    total = len(patient_texts(transcript))
    last = flag[0] if flag else total

    st.button("Next turn", on_click=advance_replay, disabled=turn >= last, key="next_turn")
    st.caption("Patient turn " + str(turn) + " of " + str(last))
    if flag and turn >= flag[0]:
        st.error(MESSAGES[flag[1]])
    left, right = st.columns(2)
    with left:
        render_chat(transcript_until(transcript, turn))
        if turn >= last:
            st.success("Interview complete")
    with right:
        render_note_panel(fields_visible_at(turn, supports, note), not_located)
        judge_section(transcript, note, "replay:" + source, enabled=True)


def main():
    st.header(HEADER)
    mode = st.sidebar.radio("Mode", ["Replay", "Live"])
    if mode == "Live":
        live_mode()
    else:
        replay_mode()


main()
