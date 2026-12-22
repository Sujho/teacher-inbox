"""The classroom library is a small local substitute for the curriculum service."""

import base64
import json
import re
from pathlib import Path

from openai import pydantic_function_tool
from pydantic import BaseModel, Field


class Search(BaseModel):
    grade: int
    subject: str
    query: str
    return_count: int = Field(gt=0)


class CreateImages(BaseModel):
    prompts: list[str] = Field(description="One complete prompt per image to create.")


class EditImages(CreateImages):
    source_image_urls: list[str] = Field(description="Image filenames from this conversation.")


TOOLS = {
    "search_textbook": (Search, "Find textbook explanations and examples."),
    "search_questions": (Search, "Find focused practice questions and exercises."),
    "search_artefacts": (Search, "Find precise formulas, definitions, facts, or diagrams."),
    "create_images": (
        CreateImages,
        "Create new images such as diagrams, drawings or concept maps.",
    ),
    "edit_images": (EditImages, "Use images in this conversation to produce edited images."),
}
LIBRARY = json.loads(Path(__file__).with_name("library.json").read_text(encoding="utf8"))


def declarations():
    return [
        {"type": "function", **pydantic_function_tool(cls, name=name, description=desc)["function"]}
        for name, (cls, desc) in TOOLS.items()
    ]


def search(tool, request):
    rows = LIBRARY.get(tool.removeprefix("search_"), [])
    words = set(re.findall(r"\w{3,}", request.query.lower()))
    hits = []
    for grade, subject, body in rows:
        if grade == request.grade and subject.casefold() == request.subject.casefold():
            score = len(words.intersection(re.findall(r"\w+", body.lower())))
            if score:
                hits.append((score, body))
    return {"chunks": [body for _, body in sorted(hits, reverse=True)[: request.return_count]]}


def execute(call, client, media):
    args = TOOLS[call.name][0].model_validate_json(call.arguments)
    if isinstance(args, Search):
        return search(call.name, args)
    if len(args.prompts) > 4:
        return {"error": "At most four images per call."}
    sources = []
    if isinstance(args, EditImages):
        for name in args.source_image_urls:
            if not name.endswith((".png", ".jpg")) or not media.path(name).is_file():
                return {"error": "Choose images in this conversation."}
            sources.append((name, media.path(name).read_bytes()))
        if not sources:
            return {"error": "Editing requires an existing image."}
    images = []
    for prompt in args.prompts:
        params = {"model": "gpt-image-2", "prompt": prompt, "output_format": "png"}
        result = (
            client.images.edit(image=sources, **params)
            if sources
            else client.images.generate(**params)
        )
        images.append(media.save(base64.b64decode(result.data[0].b64_json), "png"))
    return {"images": images}
