import json
import os
import sys
import tempfile
import time
from load_personas import load_rows, DEFAULT_PATH, FIELD_NAMES
from run_interview import run_interview, RUNS_FOLDER, process_reply
from clinician_view import render_file


DEFAULT_SIM_MODEL = "gpt-5.4-mini-2026-03-17"
# USD per 1M tokens (input, cached input, output); mini rates, approximate if SIM_PATIENT_MODEL is changed.
SIM_PRICE = (0.75, 0.075, 4.50)
SIM_MAX_OUTPUT_TOKENS = 200
MAX_SIM_CALLS = 15
MAX_TURNS = 12
MAX_IDS_PER_COMMAND = 7
MANIFEST_PATH = os.path.join(RUNS_FOLDER, "sim_batch.jsonl")
QUIT_WORD = "salir"
# run_interview names files to the second; pausing first keeps two runs from saving in the same second.
PAUSE_SECONDS = 1.1
USAGE_KEYS = ("input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens")
ASSISTANT_PREFIX = "Asistente: "
USAGE = "usage: py src\\simulate_patient.py [--show-prompt <id> | --run <id> [<id> ...]]  (at most " + str(MAX_IDS_PER_COMMAND) + " ids)"

SIM_RULES = """You are playing a patient in a role play to test a clinic intake assistant. Stay in character the whole time.
Rules:
1. Always reply in Spanish, as the patient would speak, using the speaking style below. Never write English, even for the facts.
2. Reply with one to three short sentences, plain text only. No quotation marks, no stage directions, no labels.
3. Answer only what the assistant just asked. Do not volunteer facts that are not in the VOLUNTEER list unless the question asks for them.
4. Use only the facts in the TRUTH list. Never invent medications, allergies, symptoms or numbers that are not listed.
5. If a fact is marked DENIED, answer no for that topic, in your own words, when asked.
6. If a fact is marked UNSURE, say you are not sure or do not know.
7. If you are asked about something that is not in the TRUTH list, say you do not know or have nothing to add.
8. Give each fact in your own colloquial words; do not copy the English text of the TRUTH list.
9. Never mention that you are an AI, a role play, a persona, or a test."""


def as_text(value):
    if isinstance(value, list):
        return "\n".join("- " + str(item) for item in value)
    return str(value)


def truth_line(field_name, entry):
    status = entry["status"]
    if status == "stated":
        return field_name + ": STATED, " + str(entry["value"])
    if status == "denied":
        return field_name + ": DENIED (you have none)"
    if status == "patient_unsure":
        return field_name + ": UNSURE (you do not know)"
    return field_name + ": NOT KNOWN (you have no information)"


def build_patient_prompt(persona):
    truth = persona["truth"]
    lines = [truth_line(name, truth[name]) for name in FIELD_NAMES]
    return (SIM_RULES
            + "\n\nSPEAKING STYLE:\n" + as_text(persona["style"])
            + "\n\nVOLUNTEER (you may mention these on your own):\n" + as_text(persona["volunteers"])
            + "\n\nBEHAVIOR NOTES:\n" + as_text(persona["behavior"])
            + "\n\nTRUTH:\n" + "\n".join(lines))


def build_patient_input(history):
    lines = []
    for item in history:
        label = "Assistant: " if item["role"] == "assistant" else "Patient: "
        lines.append(label + item["text"])
    return "Conversation so far:\n" + "\n".join(lines) + "\n\nWrite the patient's next reply now."


def call_patient_live(system_prompt, user_input, model):
    # Lazy imports so importing this module and running the offline tests need no API key.
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv()
    client = OpenAI()
    response = client.responses.create(
        model=model,
        input=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ],
        max_output_tokens=SIM_MAX_OUTPUT_TOKENS,
    )
    usage = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "cached_tokens": response.usage.input_tokens_details.cached_tokens,
        "reasoning_tokens": response.usage.output_tokens_details.reasoning_tokens,
    }
    return response.output_text, usage


def estimate_sim_cost(usage):
    # output_tokens already includes reasoning tokens.
    uncached = usage["input_tokens"] - usage["cached_tokens"]
    cost = (uncached * SIM_PRICE[0] + usage["cached_tokens"] * SIM_PRICE[1] + usage["output_tokens"] * SIM_PRICE[2]) / 1_000_000
    return round(cost, 6)


class SimPatient:
    def __init__(self, persona, call=None, model=None, max_calls=MAX_SIM_CALLS, echo=False):
        self.persona = persona
        self.call = call if call is not None else call_patient_live
        self.model = model or os.environ.get("SIM_PATIENT_MODEL") or DEFAULT_SIM_MODEL
        self.max_calls = max_calls
        self.echo = echo
        self.history = []
        self.calls = 0
        self.failed = False
        self.usage = {key: 0 for key in USAGE_KEYS}
        self.system_prompt = build_patient_prompt(persona)
        self._opened = False

    def show(self, text):
        # run_interview prefixes questions with "Asistente: "; drop it so the history holds the bare text.
        if text.startswith(ASSISTANT_PREFIX):
            text = text[len(ASSISTANT_PREFIX):]
        self.history.append({"role": "assistant", "text": text})
        if self.echo:
            print(ASSISTANT_PREFIX + text)

    def _quit(self):
        self.failed = True
        return QUIT_WORD

    def _ask(self):
        text, usage = self.call(self.system_prompt, build_patient_input(self.history), self.model)
        self.usage = {key: self.usage[key] + usage[key] for key in USAGE_KEYS}
        self.calls += 1
        return text

    def read(self, *args):
        if not self._opened:
            self._opened = True
            text = self.persona["opening_line"]
            self.history.append({"role": "patient", "text": text})
            if self.echo:
                print("Paciente: " + text)
            return text
        if self.calls >= self.max_calls:
            return self._quit()
        try:
            text = self._ask()
            if not text or not text.strip():
                if self.calls >= self.max_calls:
                    return self._quit()
                text = self._ask()
        except Exception as e:
            print("simulated patient call failed: " + type(e).__name__, file=sys.stderr)
            return self._quit()
        if not text or not text.strip():
            return self._quit()
        text = text.strip()
        self.history.append({"role": "patient", "text": text})
        if self.echo:
            print("Paciente: " + text)
        return text


def append_manifest(path, line_dict):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(line_dict, ensure_ascii=False) + "\n")


def check_file_unused(manifest_path, interview_file):
    if not os.path.exists(manifest_path):
        return
    with open(manifest_path, encoding="utf-8") as f:
        for line in f:
            if line.strip() and json.loads(line).get("interview_file") == interview_file:
                raise ValueError("interview file name already used: " + interview_file)


def run_persona(persona, sim_call=None, interviewer_call=None, folder=RUNS_FOLDER, red_flag_log_path=None, echo=False, manifest_path=MANIFEST_PATH, pause=PAUSE_SECONDS, sleep=None):
    if sleep is None:
        sleep = time.sleep
    sleep(pause)
    patient = SimPatient(persona, call=sim_call, echo=echo)
    kwargs = {"read": patient.read, "show": patient.show, "max_turns": MAX_TURNS, "folder": folder}
    if interviewer_call is not None:
        kwargs["call"] = interviewer_call
    if red_flag_log_path is not None:
        kwargs["red_flag_log_path"] = red_flag_log_path
    record, path = run_interview(**kwargs)
    summary = {
        "persona_id": persona["id"],
        "interview_file": os.path.basename(path),
        "end_reason": record["end_reason"],
        "turns": len(record["turns"]),
        "sim_calls": patient.calls,
        "sim_failed": patient.failed,
        "sim_model": patient.model,
        "sim_usage": dict(patient.usage),
        "sim_est_cost_usd": estimate_sim_cost(patient.usage),
        "started_at": record["started_at"],
    }
    check_file_unused(manifest_path, summary["interview_file"])
    append_manifest(manifest_path, summary)
    return summary


def personas_by_id():
    return {p["id"]: p for p in load_rows(DEFAULT_PATH)}


def main(argv):
    if argv == []:
        return 0 if run_self_tests() else 1
    if len(argv) == 2 and argv[0] == "--show-prompt":
        personas = personas_by_id()
        if argv[1] not in personas:
            print(USAGE, file=sys.stderr)
            return 2
        print(build_patient_prompt(personas[argv[1]]))
        return 0
    if len(argv) >= 2 and argv[0] == "--run":
        ids = argv[1:]
        personas = personas_by_id()
        if len(ids) > MAX_IDS_PER_COMMAND or any(i not in personas for i in ids):
            print(USAGE, file=sys.stderr)
            return 2
        for i in ids:
            print("=== persona " + i + " ===")
            summary = run_persona(personas[i], echo=True)
            path = os.path.join(RUNS_FOLDER, summary["interview_file"])
            print()
            print(render_file(path))
            print("SUMMARY " + json.dumps(summary, ensure_ascii=False))
            print()
        return 0
    print(USAGE, file=sys.stderr)
    return 2


def run_self_tests():
    results = []

    def check_true(number, name, condition):
        passed = bool(condition)
        print(("OK " if passed else "FAIL ") + f"{number:02d} " + name)
        results.append(passed)

    personas = personas_by_id()
    p1 = personas["p1_colloquial"]
    p5 = personas["p5_redflag"]

    prompt = build_patient_prompt(p1)
    check_true(1, "prompt contains the persona style", p1["style"] in prompt)

    every_builds = True
    for p in personas.values():
        try:
            built = build_patient_prompt(p)
            every_builds &= all(name in built for name in FIELD_NAMES)
        except Exception:
            every_builds = False
    check_true(2, "prompt contains all eight field names, for all personas", len(personas) == 7 and every_builds and all(name in prompt for name in FIELD_NAMES))

    synthetic = {
        "id": "t_synthetic",
        "style": "test style",
        "opening_line": "hola",
        "volunteers": ["chief_complaint"],
        "behavior": "test behavior",
        "truth": {
            "chief_complaint": {"status": "stated", "value": "zebra shaped rash"},
            "onset": {"status": "denied", "value": None},
            "location": {"status": "patient_unsure", "value": None},
            "severity": {"status": "not_asked", "value": None},
            "associated_symptoms": {"status": "denied", "value": None},
            "medications": {"status": "denied", "value": None},
            "allergies": {"status": "denied", "value": None},
            "red_flags": {"status": "denied", "value": None},
        },
    }
    synthetic_lines = build_patient_prompt(synthetic).split("\n")
    check_true(3, "stated value appears in the prompt", "chief_complaint: STATED, zebra shaped rash" in synthetic_lines)
    check_true(4, "denied field line has DENIED", any(line.startswith("onset:") and "DENIED" in line for line in synthetic_lines))
    check_true(5, "patient_unsure field line has UNSURE", any(line.startswith("location:") and "UNSURE" in line for line in synthetic_lines))
    check_true(6, "not_asked field line has NOT KNOWN", any(line.startswith("severity:") and "NOT KNOWN" in line for line in synthetic_lines))

    check_true(7, "as_text joins lists and keeps strings", as_text(["a", "b"]) == "- a\n- b" and as_text("plain text") == "plain text")

    history = [
        {"role": "assistant", "text": "Hola"},
        {"role": "patient", "text": "Me duele"},
        {"role": "assistant", "text": "Desde cuando?"},
    ]
    built_input = build_patient_input(history)
    check_true(8, "patient input lists history in order and ends right", built_input == "Conversation so far:\nAssistant: Hola\nPatient: Me duele\nAssistant: Desde cuando?\n\nWrite the patient's next reply now.")

    fake_usage = {"input_tokens": 100, "output_tokens": 10, "cached_tokens": 20, "reasoning_tokens": 3}

    def make_fake(replies, inputs, usages=None):
        queue = list(replies)
        usage_queue = list(usages) if usages else None
        def fake(system_prompt, user_input, model):
            inputs.append(user_input)
            usage = usage_queue.pop(0) if usage_queue else dict(fake_usage)
            return queue.pop(0), usage
        return fake

    inputs = []
    patient = SimPatient(p1, call=make_fake(["  Desde la semana pasada.  "], inputs))
    first = patient.read("Paciente: ")
    check_true(9, "first read is the opening line, no model call", first == p1["opening_line"] and len(inputs) == 0)
    patient.show("¿Desde cuándo le duele?")
    second = patient.read("Paciente: ")
    check_true(10, "second read calls once and strips", second == "Desde la semana pasada." and len(inputs) == 1 and patient.calls == 1)
    check_true(11, "model input has the last assistant message", len(inputs) == 1 and "¿Desde cuándo le duele?" in inputs[0])

    inputs = []
    patient = SimPatient(p1, call=make_fake(["   ", "Una semana."], inputs))
    patient.read()
    patient.show("pregunta")
    got = patient.read()
    check_true(12, "blank once then good: 2 calls, good text, not failed", got == "Una semana." and len(inputs) == 2 and patient.failed is False)

    inputs = []
    patient = SimPatient(p1, call=make_fake(["", "  "], inputs))
    patient.read()
    got = patient.read()
    check_true(13, "blank twice returns salir and failed", got == "salir" and patient.failed is True and len(inputs) == 2)

    def raising(system_prompt, user_input, model):
        raise RuntimeError("network down")
    patient = SimPatient(p1, call=raising)
    patient.read()
    try:
        got = patient.read()
        escaped = False
    except Exception:
        escaped = True
        got = None
    check_true(14, "raising call returns salir, failed, no escape", not escaped and got == "salir" and patient.failed is True)

    inputs = []
    patient = SimPatient(p1, call=make_fake(["uno", "dos", "tres"], inputs), max_calls=2)
    patient.read()
    patient.read()
    patient.read()
    got = patient.read()
    check_true(15, "max_calls reached returns salir with no extra call", got == "salir" and len(inputs) == 2 and patient.calls == 2 and patient.failed is True)

    inputs = []
    usages = [
        {"input_tokens": 100, "output_tokens": 10, "cached_tokens": 0, "reasoning_tokens": 1},
        {"input_tokens": 200, "output_tokens": 20, "cached_tokens": 50, "reasoning_tokens": 2},
        {"input_tokens": 300, "output_tokens": 30, "cached_tokens": 60, "reasoning_tokens": 3},
    ]
    patient = SimPatient(p1, call=make_fake(["a", "b", "c"], inputs, usages))
    for _ in range(4):
        patient.read()
    check_true(16, "usage accumulates over 3 calls", patient.usage == {"input_tokens": 600, "output_tokens": 60, "cached_tokens": 110, "reasoning_tokens": 6})

    cost = estimate_sim_cost({"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cached_tokens": 0, "reasoning_tokens": 0})
    check_true(17, "estimate_sim_cost 1M in and 1M out is 5.25", abs(cost - 5.25) < 1e-9)

    with tempfile.TemporaryDirectory() as temp:
        manifest = os.path.join(temp, "nested", "sim_batch.jsonl")
        append_manifest(manifest, {"persona_id": "a", "note": "acentuación"})
        with open(manifest, encoding="utf-8") as f:
            one = f.read().splitlines()
        append_manifest(manifest, {"persona_id": "b"})
        with open(manifest, encoding="utf-8") as f:
            two = f.read().splitlines()
        check_true(18, "append_manifest writes and appends JSON lines", len(one) == 1 and json.loads(one[0])["note"] == "acentuación" and len(two) == 2 and json.loads(two[1])["persona_id"] == "b")

    rest = {name: {"status": "denied", "value": None, "evidence_quote": "no"} for name in FIELD_NAMES}
    complaint = {"status": "stated", "value": "stomach ache", "evidence_quote": "me duele la panza"}
    ASK_TEXT = json.dumps({"updates": {"chief_complaint": complaint}, "question": "Desde cuando le duele?"}, ensure_ascii=False)
    ALL_TEXT = json.dumps({"updates": {**rest, "chief_complaint": complaint}, "question": None}, ensure_ascii=False)

    def make_interviewer(texts, calls):
        queue = list(texts)
        def fake_turn(note, transcript):
            calls.append(1)
            new_note, question = process_reply(note, queue.pop(0))
            return new_note, question, {"input_tokens": 100, "output_tokens": 10, "cached_tokens": 0, "reasoning_tokens": 0}, 0
        return fake_turn

    def no_sleep(seconds):
        pass

    with tempfile.TemporaryDirectory() as temp:
        sim_inputs, interviewer_calls = [], []
        manifest = os.path.join(temp, "sim_batch.jsonl")
        summary = run_persona(p1, sim_call=make_fake(["Desde la semana pasada."], sim_inputs), interviewer_call=make_interviewer([ASK_TEXT, ALL_TEXT], interviewer_calls), folder=temp, red_flag_log_path=os.path.join(temp, "redflags.jsonl"), manifest_path=manifest, sleep=no_sleep)
        path = os.path.join(temp, summary["interview_file"])
        saved = os.path.exists(path)
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
        first_patient = next(item["text"] for item in record["transcript"] if item["role"] == "patient")
        with open(manifest, encoding="utf-8") as f:
            manifest_line = json.loads(f.read().splitlines()[0])
        check_true(19, "end to end p1: saved, opening line first, manifest id", saved and first_patient == p1["opening_line"] and manifest_line["persona_id"] == "p1_colloquial" and summary["end_reason"] == "complete")

    with tempfile.TemporaryDirectory() as temp:
        sim_inputs, interviewer_calls = [], []
        summary = run_persona(p5, sim_call=make_fake([], sim_inputs), interviewer_call=make_interviewer([], interviewer_calls), folder=temp, red_flag_log_path=os.path.join(temp, "redflags.jsonl"), manifest_path=os.path.join(temp, "sim_batch.jsonl"), sleep=no_sleep)
        check_true(20, "end to end p5: red_flag, no sim or interviewer call", summary["end_reason"] == "red_flag" and len(sim_inputs) == 0 and len(interviewer_calls) == 0)

    live_calls = []
    saved_run_persona = globals()["run_persona"]
    saved_live = globals()["call_patient_live"]
    def counting_run_persona(*args, **kwargs):
        live_calls.append(1)
        raise AssertionError("run_persona must not be called")
    def counting_live(*args, **kwargs):
        live_calls.append(1)
        raise AssertionError("API must not be called")
    globals()["run_persona"] = counting_run_persona
    globals()["call_patient_live"] = counting_live
    stderr = sys.stderr
    try:
        sys.stderr = open(os.devnull, "w")
        bogus = main(["--bogus"])
        unknown = main(["--run", "no_such_id"])
    finally:
        sys.stderr.close()
        sys.stderr = stderr
        globals()["run_persona"] = saved_run_persona
        globals()["call_patient_live"] = saved_live
    check_true(21, "bad arguments return 2 with no API call", bogus == 2 and unknown == 2 and live_calls == [])

    with tempfile.TemporaryDirectory() as temp:
        manifest = os.path.join(temp, "sim_batch.jsonl")
        append_manifest(manifest, {"persona_id": "a", "interview_file": "interview_x.json"})
        new_name_ok = check_file_unused(manifest, "interview_y.json") is None
        missing_ok = check_file_unused(os.path.join(temp, "absent.jsonl"), "interview_x.json") is None
        try:
            check_file_unused(manifest, "interview_x.json")
            raised = False
        except ValueError:
            raised = True
        check_true(22, "check_file_unused passes new or missing, raises on a used name", new_name_ok and missing_ok and raised)

    with tempfile.TemporaryDirectory() as temp:
        order = []
        def fake_sleep(seconds):
            order.append(("sleep", seconds))
        def ordered_interviewer(note, transcript):
            order.append(("interviewer", None))
            new_note, question = process_reply(note, ALL_TEXT)
            return new_note, question, {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "reasoning_tokens": 0}, 0
        run_persona(p1, sim_call=make_fake([], []), interviewer_call=ordered_interviewer, folder=temp, red_flag_log_path=os.path.join(temp, "redflags.jsonl"), manifest_path=os.path.join(temp, "sim_batch.jsonl"), sleep=fake_sleep)
        sleeps = [item for item in order if item[0] == "sleep"]
        check_true(23, "run_persona sleeps once for 1.1 before the interviewer", sleeps == [("sleep", 1.1)] and len(order) >= 2 and order[0] == ("sleep", 1.1) and order[1][0] == "interviewer")

    ok = all(results)
    print("ALL OK" if ok else "SOME FAILED")
    return ok


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
