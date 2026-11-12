import json
import os
from datetime import datetime
from load_personas import FIELD_NAMES
from schema import IntakeNote
from model_call import check_true

MAX_TURNS = 12
RUNS_FOLDER = os.path.join(os.path.dirname(__file__), "..", "runs")
QUIT_WORD = "salir"
GREETING = "Hola, soy el asistente de admisión de la clínica. No soy médico; solo recojo información para que el personal la revise. ¿Qué le trae hoy?"
CLOSING = "Gracias por sus respuestas. El personal de la clínica revisará su información."
FAILURE_MESSAGE = "Lo siento, hubo un problema técnico. Guardaremos lo que ya tenemos para que el personal lo revise."


def save_run(record, folder=RUNS_FOLDER):
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(folder, "report_" + stamp + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return path


if __name__ == "__main__":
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
    ok &= check_true("dumped note has all eight field names", set(dumped) == set(FIELD_NAMES))
    ok &= check_true("enum became a plain string", dumped["chief_complaint"]["status"] == "not_asked")
    print("ALL OK" if ok else "SOME FAILED")