import json
import os
from datetime import datetime
from load_personas import FIELD_NAMES
from schema import IntakeNote, Finding, Status
from interview import pick_next_field, fallback_question, FALLBACK_QUESTIONS
from model_call import check_true, ReplyError, call_with_retry, empty_usage, add_usage, process_reply, MAX_ATTEMPTS
import sys
from redflags import find_red_flag, log_red_flag, MESSAGES, RED_FLAG_LOG_PATH
from clinician_view import render_file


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


def run_interview(read=input, show=print, call=call_with_retry, max_turns=MAX_TURNS, red_flag_log_path=RED_FLAG_LOG_PATH, folder=RUNS_FOLDER):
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
        transcript.append({"role": "patient", "text": patient_text})
        hit = find_red_flag(patient_text)
        if hit is not None:
            category, pattern = hit
            log_red_flag(category, pattern, patient_text, red_flag_log_path)
            show(MESSAGES[category])
            transcript.append({"role": "assistant", "text": MESSAGES[category]})
            note = note.model_copy(update={"red_flags": Finding(status=Status.stated, value=category, evidence_quote=patient_text)})
            end_reason = "red_flag"
            break
        try:
            new_note, question, usage, retries = call(note, transcript)
        except ReplyError as e:
            turns.append({"turn": turn, "usage": getattr(e, "usage", empty_usage()), "retries": MAX_ATTEMPTS - 1, "failed": True, "fallback": False})
            show(FAILURE_MESSAGE)
            end_reason = "model_failed"
            break
        note = new_note
        # A null question while fields remain must not end the interview; ask the fixed question instead.
        if (not question or not question.strip()) and pick_next_field(note) is not None:
            question = fallback_question(note)
            fallback = True
        else:
            fallback = False
        turns.append({"turn": turn, "usage": usage, "retries": retries, "failed": False, "fallback": fallback})
        if pick_next_field(note) is None:
            end_reason = "complete"
            show(CLOSING)
            transcript.append({"role": "assistant", "text": CLOSING})
            break
        if not question or not question.strip():
            # Defensive only: the fallback above should make this unreachable.
            end_reason = "no_question"
            show(CLOSING)
            transcript.append({"role": "assistant", "text": CLOSING})
            break
        if turn == max_turns:
            end_reason = "max_turns"
            show(CLOSING)
            transcript.append({"role": "assistant", "text": CLOSING})
            break
        show("Asistente: " + question)
        transcript.append({"role": "assistant", "text": question})

    usage_total = empty_usage()
    retries_total = 0
    for t in turns:
        usage_total = add_usage(usage_total, t["usage"])
        retries_total = retries_total + t["retries"]
    record = {
        "started_at": started_at,
        "interviewer_model": os.environ.get("INTERVIEWER_MODEL"),
        "end_reason": end_reason,
        "turns": turns,
        "usage_total": usage_total,
        "retries_total": retries_total,
        "transcript": transcript,
        "note": note.model_dump(mode="json"),
    }
    path = save_run(record, folder)
    show("Guardado: " + path)
    return record, path


if __name__ == "__main__":
    if "--interview" in sys.argv:
        record, path = run_interview()
        print()
        print(render_file(path))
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

    def never_called(note, transcript):
        raise AssertionError("model must not be called")

    # Red flag scenarios A and B (12 checks)
    with tempfile.TemporaryDirectory() as temp:
        log_a = os.path.join(temp, "redflags_a.jsonl")
        shown = []
        record, path = run_interview(read=make_reader(["Me duele el pecho desde ayer"]), show=shown.append, call=never_called, folder=temp, red_flag_log_path=log_a)
        ok &= check_true("redflag A: end_reason", record["end_reason"] == "red_flag")
        ok &= check_true("redflag A: model never called", record["turns"] == [])
        ok &= check_true("redflag A: message shown", MESSAGES["chest_pain"] in shown)
        flag = record["note"]["red_flags"]
        ok &= check_true("redflag A: status stated", flag["status"] == "stated")
        ok &= check_true("redflag A: value and quote", flag["value"] == "chest_pain" and flag["evidence_quote"] == "Me duele el pecho desde ayer")
        ok &= check_true("redflag A: transcript ends with escalation", record["transcript"][-1] == {"role": "assistant", "text": MESSAGES["chest_pain"]})
        with open(log_a, encoding="utf-8") as f:
            log_lines = f.read().splitlines()
        ok &= check_true("redflag A: hit logged", len(log_lines) == 1 and json.loads(log_lines[0])["category"] == "chest_pain")

    with tempfile.TemporaryDirectory() as temp:
        log_b = os.path.join(temp, "redflags_b.jsonl")
        shown = []
        record, path = run_interview(read=make_reader(["me duele la panza", "Ya no quiero seguir"]), show=shown.append, call=make_model([ASK_TEXT]), folder=temp, red_flag_log_path=log_b)
        ok &= check_true("redflag B: end_reason", record["end_reason"] == "red_flag")
        ok &= check_true("redflag B: one model turn only", len(record["turns"]) == 1)
        ok &= check_true("redflag B: softer message shown", MESSAGES["self_harm"] in shown)
        ok &= check_true("redflag B: value", record["note"]["red_flags"]["value"] == "self_harm")
        ok &= check_true("redflag B: earlier field kept", record["note"]["chief_complaint"]["status"] == "stated")

    # Step 14e: the six loop scenarios, no_question replaced by fallback in step 15d (21 checks)
    def failing_turn(note, transcript):
        error = ReplyError("scripted failure")
        error.usage = FAKE_USAGE
        raise error

    def run_case(temp, replies, call, **extra):
        shown = []
        record, path = run_interview(read=make_reader(replies), show=shown.append, call=call, folder=temp, red_flag_log_path=os.path.join(temp, "redflags.jsonl"), **extra)
        return record, shown

    with tempfile.TemporaryDirectory() as temp:
        record, shown = run_case(temp, ["me duele la panza"], make_model([ALL_TEXT]))
        ok &= check_true("loop complete: end_reason", record["end_reason"] == "complete")
        ok &= check_true("loop complete: closing shown", CLOSING in shown)
        ok &= check_true("loop complete: one turn", len(record["turns"]) == 1)
        ok &= check_true("loop complete: usage summed", record["usage_total"]["input_tokens"] == 100)

        record, shown = run_case(temp, ["me duele la panza", "salir"], make_model([NO_QUESTION_TEXT]))
        expected_fallback = FALLBACK_QUESTIONS["onset"]
        assistant_shown = [line for line in shown if line.startswith("Asistente: ")]
        assistant_texts = [item["text"] for item in record["transcript"] if item["role"] == "assistant" and item["text"] != GREETING]
        ok &= check_true("loop fallback: end_reason is not no_question", record["end_reason"] != "no_question")
        ok &= check_true("loop fallback: first assistant line is the fallback", len(assistant_shown) > 0 and assistant_shown[0] == "Asistente: " + expected_fallback)
        ok &= check_true("loop fallback: first turn marked fallback", record["turns"][0]["fallback"] is True)
        ok &= check_true("loop fallback: transcript has the fallback", len(assistant_texts) > 0 and assistant_texts[0] == expected_fallback)

        BLANK_QUESTION_TEXT = json.dumps({"updates": {"chief_complaint": {"status": "stated", "value": "stomach ache", "evidence_quote": "me duele la panza"}}, "question": ""}, ensure_ascii=False)
        record, shown = run_case(temp, ["me duele la panza", "salir"], make_model([BLANK_QUESTION_TEXT]))
        ok &= check_true("loop fallback: blank question", record["end_reason"] != "no_question" and record["turns"][0]["fallback"] is True)

        record, shown = run_case(temp, ["a", "b"], make_model([ASK_TEXT, ASK_TEXT]), max_turns=2)
        ok &= check_true("loop max_turns: end_reason", record["end_reason"] == "max_turns")
        ok &= check_true("loop max_turns: two turns", len(record["turns"]) == 2)
        ok &= check_true("loop max_turns: question asked once", shown.count("Asistente: Desde cuando le duele?") == 1)

        record, shown = run_case(temp, ["me duele la panza"], failing_turn)
        ok &= check_true("loop model_failed: end_reason", record["end_reason"] == "model_failed")
        ok &= check_true("loop model_failed: message shown", FAILURE_MESSAGE in shown)
        ok &= check_true("loop model_failed: failed turn recorded", record["turns"][0]["failed"] is True and record["turns"][0]["retries"] == MAX_ATTEMPTS - 1)
        ok &= check_true("loop model_failed: usage counted", record["usage_total"]["input_tokens"] == 100)

        record, shown = run_case(temp, ["Salir"], never_called)
        ok &= check_true("loop patient_quit: end_reason", record["end_reason"] == "patient_quit")
        ok &= check_true("loop patient_quit: no turns", record["turns"] == [])
        ok &= check_true("loop patient_quit: transcript is greeting only", len(record["transcript"]) == 1)

        retry_log = os.path.join(temp, "retries.jsonl")

        def retrying_turn(note, transcript):
            texts = iter(["this is not json", ASK_TEXT])
            def fake_raw(n, t):
                return next(texts), FAKE_USAGE
            return call_with_retry(note, transcript, call=fake_raw, log_path=retry_log)

        record, shown = run_case(temp, ["me duele la panza", "salir"], retrying_turn)
        ok &= check_true("loop retry: retries_total", record["retries_total"] == 1)
        ok &= check_true("loop retry: both attempts counted", record["usage_total"]["input_tokens"] == 200)
        with open(retry_log, encoding="utf-8") as f:
            ok &= check_true("loop retry: one retry logged", len(f.read().splitlines()) == 1)

    print("ALL OK" if ok else "SOME FAILED")