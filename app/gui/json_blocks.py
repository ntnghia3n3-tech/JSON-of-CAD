"""Find which model block (base or operation) contains a text position. No Qt, no CAD imports."""
import json
from json.decoder import scanstring


class Block:
    """One shape in the JSON text. index is None for the base, else the operation number."""
    def __init__(self, start, end, index, value):
        self.start, self.end, self.index, self.value = start, end, index, value

    @property
    def is_base(self):
        return self.index is None

    @property
    def shape(self):
        return self.value if self.is_base else self.value.get("shape")

    @property
    def operation(self):
        return "base" if self.is_base else self.value.get("operation")


def _skip(text, pos):
    while pos < len(text) and text[pos] in " \t\r\n\ufeff":
        pos += 1
    return pos


def _block(text, start, end, index, value):
    # Include the indentation before the block and the comma after it, so that a
    # cursor moving up or down along column 0 or the line end is still in the block.
    while start > 0 and text[start - 1] in " \t":
        start -= 1
    while end < len(text) and text[end] in " \t,":
        end += 1
        if text[end - 1] == ",":
            break
    return Block(start, end, index, value)


def find_blocks(text):
    """Return the blocks in text. While the JSON is incomplete, return those before the error."""
    blocks = []
    decoder = json.JSONDecoder()
    try:
        pos = _skip(text, 0)
        if text[pos] != "{":
            return blocks
        pos = _skip(text, pos + 1)
        while text[pos] == '"':
            key_start = pos
            key, pos = scanstring(text, pos + 1, True)
            pos = _skip(text, pos)
            if text[pos] != ":":
                return blocks
            pos = _skip(text, pos + 1)
            if key == "operations" and text[pos] == "[":
                pos = _skip(text, pos + 1)
                index = 0
                while text[pos] != "]":
                    start = pos
                    value, pos = decoder.raw_decode(text, pos)
                    if isinstance(value, dict):
                        blocks.append(_block(text, start, pos, index, value))
                    index += 1
                    pos = _skip(text, pos)
                    if text[pos] == ",":
                        pos = _skip(text, pos + 1)
                    elif text[pos] != "]":
                        return blocks
                pos += 1
            else:
                value, pos = decoder.raw_decode(text, pos)
                if key == "base" and isinstance(value, dict):
                    blocks.append(_block(text, key_start, pos, None, value))
            pos = _skip(text, pos)
            if text[pos] != ",":
                return blocks
            pos = _skip(text, pos + 1)
    except (ValueError, IndexError, RecursionError):
        pass  # Normal while typing; Validate and Build report the syntax error.
    return blocks


def block_at(blocks, pos):
    """Return the block containing pos. A block that starts at pos wins over one that ends there."""
    found = None
    for block in blocks:
        if block.start <= pos <= block.end:
            found = block
    return found


def python_index(text, qt_position):
    """Convert a Qt position (UTF-16 units) to a Python string index."""
    if text.isascii():
        return qt_position
    return len(text.encode("utf-16-le")[:2 * qt_position].decode("utf-16-le", "ignore"))
