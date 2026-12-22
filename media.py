"""Local media for one conversation. Files are referenced by opaque names."""

import base64
import io
import re
from pathlib import Path
from uuid import uuid4

import pymupdf
from markdown_it import MarkdownIt

from contracts import GenerateDocumentSpec

TYPES = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}
NAME = re.compile(r"[0-9a-f]{32}\.(png|jpg|pdf)")
PAGE = pymupdf.paper_rect("a4")


class Media:
    def __init__(self, folder: Path):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)

    def path(self, name: str):
        if not NAME.fullmatch(name):
            raise ValueError("Unrecognised attachment reference")
        return self.folder / name

    def save(self, data: bytes, ext: str):
        name = f"{uuid4().hex}.{ext}"
        self.path(name).write_bytes(data)
        return name

    def upload(self, mime: str, encoded: str):
        raw = base64.b64decode(encoded, validate=True)
        if mime not in TYPES or not raw.startswith(
            {
                "image/png": b"\x89PNG\r\n\x1a\n",
                "image/jpeg": b"\xff\xd8\xff",
                "application/pdf": b"%PDF-",
            }[mime]
        ):
            raise ValueError("Choose a PDF, PNG or JPEG file")
        name = self.save(raw, TYPES[mime])
        url = f"data:{mime};base64,{encoded}"
        if mime == "application/pdf":
            return name, {"type": "input_file", "filename": name, "file_data": url}
        return name, {"type": "input_image", "image_url": url, "detail": "auto"}

    def render(self, spec: GenerateDocumentSpec):
        md = MarkdownIt("commonmark", {"html": False}).enable("table")
        assets = pymupdf.Archive()

        def image(tokens, idx, *_):
            src = tokens[idx].attrGet("src")
            if NAME.fullmatch(src) and src.endswith((".png", ".jpg")) and self.path(src).is_file():
                assets.add(self.path(src).read_bytes(), src)
                return f'<img src="{src}" width="320">'
            return "[Image unavailable]"

        md.renderer.rules["image"] = image
        html = md.render(spec.markdown)
        css = """body {font: 11pt sans-serif; line-height:1.45; color:#183739}
          h1,h2,h3 {color:#01685e} table {border-collapse:collapse}
          th,td {border:1px solid #97bdb6;padding:5px} pre {white-space:pre-wrap}"""
        story = pymupdf.Story(html=html, user_css=css, archive=assets)
        buf = io.BytesIO()
        with pymupdf.DocumentWriter(buf) as writer:
            for _ in range(50):
                device = writer.begin_page(PAGE)
                more, _ = story.place(PAGE + (42, 42, -42, -42))
                story.draw(device)
                writer.end_page()
                if not more:
                    break
            else:
                raise ValueError("Document exceeds 50 pages")
        return self.save(buf.getvalue(), "pdf")
