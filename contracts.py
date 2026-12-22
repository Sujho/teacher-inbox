"""Teacher forms and the three structured replies."""

from typing import Annotated, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

from agent.formatting import CHAT_FORMATTING_GUIDE, DOC_FORMATTING_GUIDE


class Teacher(BaseModel):
    name: str = Field(default="Sam", min_length=1, max_length=60)
    grades: list[int] = Field(default_factory=lambda: [7], min_length=1)
    subjects: list[str] = Field(default_factory=lambda: ["Mathematics"], min_length=1)


ReactionEmoji = Literal[
    "👍",
    "✅",
    "🙏",
    "👋",
    "😊",
    "✨",
    "💡",
    "📚",
    "📝",
    "🎯",
    "⭐",
    "🤔",
]
FormRoute = Literal["documents", "grade", "reset"]
DocumentFormKind = Literal["homework", "test", "notes", "lesson_plan"]
DocumentDifficulty = Literal["easy", "medium", "hard", "mixed"]


class ActionBase(BaseModel):
    """Shared fields for every WhatsApp Flow launch action."""

    model_config = ConfigDict(extra="forbid")

    body: str = Field(
        description="Short text call-to-action accompanying the open form button.",
    )
    requestText: str = Field(
        description="Brief context to prefill the main request field.",
    )


class ArtifactBase(ActionBase):
    """Shared fields for document form launches."""

    detailsPrompt: str = Field(
        max_length=70,
        description=(
            "Ask the user one question - answer to which would most improve the artifact."
        ),
    )


class LaunchLeveledDocumentFormAction(ArtifactBase):
    """Request to collect homework/test document-generation details."""

    route: Literal["documents"]
    kind: Literal["homework", "test"] = Field(
        description="Homework or test document type to preselect in the form.",
    )
    difficulty: DocumentDifficulty = Field(
        description="Difficulty to preselect for homework/test material.",
    )


class LaunchUnleveledDocumentFormAction(ArtifactBase):
    """Request to collect notes/lesson-plan document-generation details."""

    route: Literal["documents"]
    kind: Literal["notes", "lesson_plan"] = Field(
        description="Notes or lesson-plan document type to preselect in the form.",
    )


LaunchDocumentFormAction = LaunchLeveledDocumentFormAction | LaunchUnleveledDocumentFormAction


class LaunchGradeFormAction(ActionBase):
    """Request to collect grading inputs."""

    route: Literal["grade"]


class LaunchResetFormAction(ActionBase):
    """Request to collect profile reset details."""

    route: Literal["reset"]


LaunchFormAction = LaunchDocumentFormAction | LaunchGradeFormAction | LaunchResetFormAction


ChatText: TypeAlias = Annotated[
    str,
    Field(
        description=f"Short chat text. Keep it brief and focused on what the user should read now.\n\n{CHAT_FORMATTING_GUIDE}",
    ),
]

ChatTexts: TypeAlias = Annotated[
    list[ChatText],
    Field(description="Sequential chat messages."),
]

DocumentMarkdown: TypeAlias = Annotated[
    str,
    Field(
        description=f"Complete markdown content.\n\n{DOC_FORMATTING_GUIDE}",
    ),
]


class GenerateDocumentSpec(BaseModel):
    """One PDF document to render after the LLM turn."""

    title: str = Field(description="Document title.")
    caption: ChatText
    markdown: DocumentMarkdown


class GenerateImageSpec(BaseModel):
    """One image attachment to send after the LLM turn."""

    url: str = Field(description="Generated image URL")
    caption: ChatText


class LlmResponse(BaseModel):
    """Final reply split into chat bubbles."""

    reaction: ReactionEmoji | None = Field(
        default=None,
        description=("Optional emoji to acknowledge the inbound message or add warmth."),
    )
    texts: ChatTexts


class ChatLlmResponse(LlmResponse):
    """Conversational reply with optional images or form launches."""

    images: list[GenerateImageSpec] = Field(
        default_factory=list,
        description="Generated images to send as standalone attachments.",
    )
    actions: list[LaunchFormAction] = Field(
        default_factory=list,
        description="Form launches needed before structured generation or profile updates.",
    )


class DocumentLlmResponse(LlmResponse):
    """Document harness reply with PDFs to render."""

    documents: list[GenerateDocumentSpec] = Field(
        description="Ordered PDFs to render.",
    )


class GradeLlmResponse(LlmResponse):
    """Grade harness reply with one PDF report to render."""

    report: GenerateDocumentSpec
