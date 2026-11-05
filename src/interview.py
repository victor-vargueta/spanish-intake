from load_personas import FIELD_NAMES
from schema import Finding, IntakeNote, Status


def pick_next_field(note):
    """
    Given an IntakeNote, return the next field that needs to be filled in.
    If all fields are filled in, return None.
    """
    for field in FIELD_NAMES:
        finding = getattr(note, field)
        if finding.status == Status.not_asked:
            return field
    return None


if __name__ == "__main__":
    print(pick_next_field(IntakeNote()))
    print(pick_next_field(IntakeNote(chief_complaint=Finding(status=Status.stated, value="stomach ache", evidence_quote="me duele la panza"))))
    print(pick_next_field(IntakeNote(**{name: Finding(status=Status.patient_unsure, evidence_quote="no se") for name in FIELD_NAMES})))