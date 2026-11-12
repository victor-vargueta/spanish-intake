import json
import os
from datetime import datetime
from load_personas import FIELD_NAMES
from schema import IntakeNote
from interview import pick_next_field
from model_call import check_true, ReplyError, call_with_retry, empty_usage, add_usage, process_reply, MAX_ATTEMPTS
import sys

MAX_TURNS = 12
RUNS_FOLDER = os.path.join(os.path.dirname(__file__), "..", "runs")
QUIT_WORD = "salir"
GREETING = "Hola, soy el asistente de admisión de la clínica. No soy médico; solo recojo información para que el personal la revise. ¿Qué le trae hoy?"
CLOSING = "Gracias por sus respuestas. El personal de la clínica revisará su información."
FAILURE_MESSAGE = "Lo siento, hubo un problema técnico. Guardaremos lo que ya tenemos para que el personal lo revise."


def save_run(record, folder=RUNS_FOLDER):
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(folder, "interview_" + stamp + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return path


def run_interview(read=input, show=print, call=call_with_retry, max_turns=MAX_TURNS, folder=RUNS_FOLDER):
    end_reason = None
    note = IntakeNote()
    transcript = [{"role": "assistant", "text": GREETING}]
    turns = []
    started_at = datetime.now().isoformat(timespec="seconds")
    show(GREETING)
    for turn in range(1, max_turns + 1):
        patient_text = read("Paciente: ").strip()
        if patient_text.lower() == QUIT_WORD:
            end_reason = "patient_quit"
            break
        transcript.append({"role": "patient", "text": patient_text})  # new
        try:
            new_note, question, usage, retries = call(note, transcript)  # fixed
        except ReplyError as e:  # fixed
            turns.append({"turn": turn, "usage": getattr(e, "usage", empty_usage()), "retries": MAX_ATTEMPTS - 1, "failed": True})  # new
            show(FAILURE_MESSAGE)
            end_reason = "model_failed"
            break
        note = new_note  # new
        turns.append({"turn": turn, "usage": usage, "retries": retries, "failed": False})  # new
        if pick_next_field(note) is None:  # new
            end_reason = "complete"
            show(CLOSING)
            transcript.append({"role": "assistant", "text": CLOSING})
            break
        if not question or not question.strip():  # new
            end_reason = "no_question"
            show(CLOSING)
            transcript.append({"role": "assistant", "text": CLOSING})
            break
        if turn == max_turns:  # new
            end_reason = "max_turns"
            show(CLOSING)
            transcript.append({"role": "assistant", "text": CLOSING})
            break
        show("Asistente: " + question)  # new
        transcript.append({"role": "assistant", "text": question})  # new

    usage_total = empty_usage()  # moved here
    retries_total = 0  # moved here
    for t in turns:  # moved here, at 4 spaces
        usage_total = add_usage(usage_total, t["usage"])
        retries_total = retries_total + t["retries"]
    record = {  # new
        "started_at": started_at,
        "interviewer_model": os.environ.get("INTERVIEWER_MODEL"),
        "end_reason": end_reason,
        "turns": turns,
        "usage_total": usage_total,
        "retries_total": retries_total,
        "transcript": transcript,
        "note": note.model_dump(mode="json"),
    }
    path = save_run(record, folder)  # new
    show("Guardado: " + path)  # new
    return record, path  # new
        
        
if __name__ == "__main__":
    if "--interview" in sys.argv:
        run_interview()
        sys.exit(0)
    ok = True
    dumped = IntakeNote().model_dump(mode="json")
    record = {
        "end_reason": "complete",
        "transcript": [{"role": "assistant", "text": GREETING}],
        "note": dumped,
    }
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        folder = os.path.join(temp, "nested", "runs_test")
        path = save_run(record, folder)
        ok &= check_true("save_run creates the file and the missing folders", os.path.exists(path))
        with open(path, encoding="utf-8") as f:
            loaded = json.load(f)
        ok &= check_true("saved record loads back equal, accents intact", loaded == record)
        ok &= check_true("saved file name starts with interview_", os.path.basename(path).startswith("interview_"))
    ok &= check_true("dumped note has all eight field names", set(dumped) == set(FIELD_NAMES))
    ok &= check_true("enum became a plain string", dumped["chief_complaint"]["status"] == "not_asked")
    
    def make_reader(replies):
        queue = list(replies)
        def fake_read(prompt):
            return queue.pop(0)
        return fake_read

    def make_model(texts):
        queue = list(texts)
        def fake_turn(note, transcript):
            new_note, question = process_reply(note, queue.pop(0))
            return new_note, question, FAKE_USAGE, 0
        return fake_turn

    FAKE_USAGE = {"input_tokens": 100, "output_tokens": 10, "cached_tokens": 0, "reasoning_tokens": 0}

    rest = {}
    for name in FIELD_NAMES:
        rest[name] = {"status": "denied", "value": None, "evidence_quote": "no"}
    ASK_TEXT = json.dumps({"updates": {"chief_complaint": {"status": "stated", "value": "stomach ache", "evidence_quote": "me duele la panza"}}, "question": "Desde cuando le duele?"}, ensure_ascii=False)
    NO_QUESTION_TEXT = json.dumps({"updates": {"chief_complaint": {"status": "stated", "value": "stomach ache", "evidence_quote": "me duele la panza"}}, "question": None}, ensure_ascii=False)
    rest_without_complaint = {name: rest[name] for name in FIELD_NAMES if name != "chief_complaint"}
    REST_TEXT = json.dumps({"updates": rest_without_complaint, "question": None}, ensure_ascii=False)
    ALL_TEXT = json.dumps({"updates": {**rest, "chief_complaint": {"status": "stated", "value": "stomach ache", "evidence_quote": "me duele la panza"}}, "question": None}, ensure_ascii=False)
    print("ALL OK" if ok else "SOME FAILED")