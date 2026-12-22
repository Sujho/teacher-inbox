"""Teacher requests share conversation context across all three harnesses."""

from agent.model import chat
from agent.prompts import build_prompt
from contracts import ChatLlmResponse, DocumentLlmResponse, GradeLlmResponse

HARNESSES = {
    "chat": (ChatLlmResponse, "none"),
    "documents": (DocumentLlmResponse, "medium"),
    "grade": (GradeLlmResponse, "high"),
}


def respond(client, media, teacher, previous, route, content):
    schema, effort = HARNESSES[route]
    response_id, reply, trace = chat(
        client, media, previous, content, build_prompt(teacher, route), schema, effort
    )
    artifacts = []
    match reply:
        case DocumentLlmResponse():
            for spec in reply.documents:
                artifacts.append(
                    {"file": media.render(spec), "title": spec.title, "text": spec.caption}
                )
        case GradeLlmResponse():
            spec = reply.report
            artifacts.append(
                {"file": media.render(spec), "title": spec.title, "text": spec.caption}
            )
        case ChatLlmResponse():
            for image in reply.images:
                if not image.url.endswith((".png", ".jpg")) or not media.path(image.url).is_file():
                    raise ValueError("The model referenced an unavailable image.")
                artifacts.append({"file": image.url, "title": "Image", "text": image.caption})
    return response_id, reply, artifacts, trace
