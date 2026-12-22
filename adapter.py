"""The local phone substitutes browser forms for WhatsApp Flows."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from agent.service import respond
from contracts import DocumentDifficulty, DocumentFormKind, Teacher


class Upload(BaseModel):
    name: str = Field(max_length=240)
    mime: str
    data: str
    label: Literal["Attachment", "Question paper", "Marking guide", "Student work"] = "Attachment"


class Submission(BaseModel):
    route: Literal["chat", "documents", "grade", "reset"] = "chat"
    text: str = Field(default="", max_length=12000)
    files: list[Upload] = Field(default_factory=list, max_length=6)
    kind: DocumentFormKind | None = None
    difficulty: DocumentDifficulty | None = None
    details: str = Field(default="", max_length=2000)
    teacher: Teacher | None = None

    @model_validator(mode="after")
    def complete(self):
        if self.route == "reset" and not self.teacher:
            raise ValueError("Missing teacher profile.")
        if self.route == "documents":
            if not self.kind or not self.text.strip() or len(self.text) > 300:
                raise ValueError("Enter a document type and a request of up to 300 characters.")
            if self.kind in {"test", "homework"} and not self.difficulty:
                raise ValueError("Choose a difficulty.")
        if self.route == "grade" and not any(f.label == "Student work" for f in self.files):
            raise ValueError("Attach the student's work.")
        if self.route == "chat" and not (self.text.strip() or self.files):
            raise ValueError("Send text or a file.")
        return self

    def message(self):
        if self.route != "documents":
            return self.text
        fields = {"kind": self.kind, "request_text": self.text, "details": self.details}
        if self.kind in ("homework", "test"):
            fields["difficulty"] = self.difficulty
        return "\n".join(f"{key}: {value}" for key, value in fields.items() if value)


def exchange(state, submission, media, client):
    if submission.route == "reset":
        state["teacher"] = submission.teacher.model_dump()
        state["turns"].append({"sent": [{"text": "Teacher profile updated."}], "received": []})
        return
    teacher = Teacher.model_validate(state["teacher"])
    message = submission.message()
    sent = [{"text": message}] if message else []
    content = [{"type": "input_text", "text": message}] if message else []
    for upload in submission.files:
        name, part = media.upload(upload.mime, upload.data)
        sent.append({"file": name, "title": upload.name, "text": upload.label})
        content.extend([{"type": "input_text", "text": f"{upload.label} ({name})"}, part])
    previous, reply, attachments, trace = respond(
        client, media, teacher, state.get("previous"), submission.route, content
    )
    received = [*attachments, *({"text": text} for text in reply.texts)]
    for action in getattr(reply, "actions", []):
        received.append({"text": action.body, "form": action.model_dump()})
    state["previous"] = previous
    state["turns"].append(
        {
            "sent": sent,
            "received": received,
            "reaction": reply.reaction,
            "route": submission.route,
            "trace": trace,
        }
    )
