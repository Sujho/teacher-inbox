"""Surface-specific formatting guides for LLM-facing schemas."""

from typing import Final

CHAT_FORMATTING_GUIDE: Final[str] = """
Chat formatting guide:
- Prefer plain WhatsApp text.
- Use *bold* sparingly for one key word or phrase.
- Avoid Markdown headings, tables, code fences, and LaTeX delimiters.
- Write math plainly, like x^2 + 5x + 6.
"""


DOC_FORMATTING_GUIDE: Final[str] = """
Document formatting guide:
- Use standard Markdown: # headings, **bold**, _italic_, lists, tables, block quotes, and fenced code blocks.
- Embed images using standard Markdown: `![alt text](<URL returned by the image tool>)`.
- Use clear heading hierarchy and tables when they make the material easier to study or teach.
- Write math in plain text. The local renderer does not typeset LaTeX.
"""
