from pathlib import Path

import pytest

from app.gui.json_blocks import block_at, find_blocks, python_index

EXAMPLE = (Path(__file__).resolve().parents[1] / "parameters" / "example.json").read_text(encoding="utf-8")


def index_at(text, pos):
    block = block_at(find_blocks(text), pos)
    return "none" if block is None else "base" if block.is_base else block.index


def test_every_line_of_the_example():
    found, pos = [], 0
    for line in EXAMPLE.splitlines(keepends=True):
        width = len(line.rstrip("\r\n"))
        assert index_at(EXAMPLE, pos) == index_at(EXAMPLE, pos + width)  # line start and line end
        found.append(index_at(EXAMPLE, pos))
        pos += len(line)
    assert found == ["none"] * 4 + ["base", "none", 0, 1, 2, 3, "none", "none"]


def test_blocks_on_one_line():
    text = '{"operations":[{"a":1},{"b":2}],"base":{}}'
    assert index_at(text, text.index('"a"')) == 0
    assert index_at(text, text.index('{"b"')) == 1
    assert index_at(text, text.index('"base"')) == "base"


def test_incomplete_text_never_raises():
    for cut in range(len(EXAMPLE)):
        find_blocks(EXAMPLE[:cut])


@pytest.mark.parametrize("text", ["", "[]", "null", '{"operations": 5, "base": 3}', '{"operations":[1,null]}'])
def test_wrong_types_give_no_blocks(text):
    assert find_blocks(text) == []


def test_qt_position_after_emoji():
    assert python_index("a\U0001F600b", 3) == 2
