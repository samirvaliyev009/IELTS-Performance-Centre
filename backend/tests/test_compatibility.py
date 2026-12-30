"""The application supports Python 3.11, whose f-strings cannot repeat the outer quote or hold a backslash inside the braces."""
import io
import sys
import tokenize
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FILES = [p for folder in ("backend/app", "backend/alembic", "scripts") for p in (ROOT / folder).rglob("*.py")]


def newer_notation(source: str) -> list[int]:
    found, outer = [], []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.FSTRING_START:
            quote = token.string.lstrip("rRfFbBuU")
            if any(quote[0] == o[0] and len(quote) >= len(o) or o == quote for o in outer):
                found.append(token.start[0])
            outer.append(quote)
        elif token.type == tokenize.FSTRING_END:
            outer.pop()
        elif outer and token.type == tokenize.STRING:
            text = token.string.lstrip("rRfFbBuU")
            if any(text.startswith(o) or (len(o) == 1 and o in text) for o in outer) or "\\" in text:
                found.append(token.start[0])
        elif outer and token.type == tokenize.COMMENT:
            found.append(token.start[0])
    return found


@pytest.mark.skipif(sys.version_info < (3, 12), reason="Python 3.11 finds such errors itself")
def test_no_newer_f_string_notation():
    assert newer_notation('f"{plural(2, "word")}"') and newer_notation("f'{\"\\n\".join(x)}'") and not newer_notation("f\"{plural(2, 'word')}\"")
    problems = [f"{p.relative_to(ROOT)}:{line}" for p in FILES for line in newer_notation(p.read_text(encoding="utf-8"))]
    assert len(FILES) > 40 and not problems, problems
