from enum import Enum
from pydantic import BaseModel, Field, ValidationError, model_validator

class Status(str, Enum):
    stated = "stated"
    denied = "denied"
    not_asked = "not_asked"
    patient_unsure = "patient_unsure"


class Finding(BaseModel):
    status: Status
    value: str | None = None
    evidence_quote: str | None = None
    
    @model_validator(mode="after")
    def check_consistency(self):
        if self.status == Status.stated:
            if self.value is None:
                raise ValueError("stated must have a value")
            elif self.evidence_quote is None:
                raise ValueError("stated needs an evidence quote")
        elif self.status in (Status.denied, Status.patient_unsure):
            if self.evidence_quote is None: 
                raise ValueError(f"{self.status.value} needs an evidence quote")
            elif self.value is not None:
                raise ValueError(f"{self.status.value} must not have a value")
        elif self.status == Status.not_asked:
            if self.value is not None:
                raise ValueError("not_asked must not have a value")
            elif self.evidence_quote is not None:
                raise ValueError("not_asked must not have an evidence quote")
        return self
    

class IntakeNote(BaseModel):
    chief_complaint: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    onset: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    location: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    severity: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    associated_symptoms: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    medications: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    allergies: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    red_flags: Finding = Field(default_factory=lambda: Finding(status=Status.not_asked))
    

if __name__ == "__main__":
    note = IntakeNote()
    note.location = Finding(status=Status.stated, value="North Carolina", evidence_quote="Yo vengo de Carolina del Norte")
    print("Location:", note.location)

    try:
        note.allergies = Finding(status="denied")
    except ValidationError as e:
        print("rejected:", e)
    print(note.model_dump_json(indent=2))
    