import json
import os
import unicodedata
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ezdxf
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from app.drawing.geometry import merge, number, subtract
from app.drawing.sheet import MARGIN, MARGIN_LEFT, Drawing
from app.drawing.writers import fit_dashes, measure, text_outlines, write_dxf, write_pdf
from app.geometry_builder import build_model
from app.gui.drawing_dialog import DrawingDialog

EXAMPLE = json.loads((Path(__file__).resolve().parents[1] / "parameters" / "example.json").read_text(encoding="utf-8"))
INFO = {"title": "Tấm đế", "number": "01", "owner": "Viện", "author": "Ă", "approver": "Ơ", "date": "28/12/2026"}


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def shape(operation, kind, position, **size):
    return {"operation": operation, "shape": {"type": kind, "position": position, **size}}


def draw(operations=None, **options):
    data = dict(EXAMPLE, operations=EXAMPLE["operations"] if operations is None else operations)
    return Drawing(build_model(data), INFO, measure, **options)


def texts(drawing, page=0):
    return [item[4] for item in drawing.pages[page].items if item[0] == "text"]


def test_example_is_fully_dimensioned():
    d = draw()
    assert (d.size, d.ratio, d.warnings) == ("A3", (2, 1), [])
    found = texts(d)
    assert "4×Ø5 xuyên suốt" in found
    assert (d.x_rows, d.y_rows, d.z_rows) == ([-35, 35, 50], [-15, 15, 30], [5])
    for value in ("15", "85", "100", "45", "60", "10"):
        assert value in found


def test_first_angle_layout():
    d = draw()
    assert d.place["top_y"] < d.place["front_y"]  # top view below the front view
    # A block at the back (+y) is on the left side of the view from the left, which stands on the right.
    p = draw([shape("add", "box", [0, 25, 10], length=100, width=10, height=10)]).part
    assert min(x for x, y, u, v in p.left.lines if y > 4 or v > 4) == pytest.approx(-30)
    assert max(max(x, u) for x, y, u, v in p.left.lines if min(y, v) > 4) < -15


def test_blind_and_stepped_holes():
    d = draw([shape("subtract", "cylinder", [0, 0, 5], radius=3, height=8),
              shape("subtract", "cylinder", [30, 0, 0], radius=2, height=50),
              shape("subtract", "cylinder", [30, 0, 5], radius=4, height=6),
              shape("subtract", "cylinder", [-30, 0, -5], radius=3, height=4),
              shape("subtract", "cylinder", [50, 0, 0], radius=10, height=50),
              shape("add", "cylinder", [0, 20, 10], radius=5, height=10)])
    found = texts(d)
    for text in ("Ø6 sâu 4", "Ø8 sâu 3", "Ø4 xuyên suốt", "Ø6 sâu 2 từ mặt dưới", "R10", "Ø10"):
        assert text in found
    assert d.z_rows == [5, 15]  # hole depths are not written a second time


def test_hidden_lines_do_not_repeat_visible_ones():
    p = draw().part
    assert len(p.front.lines) == 4
    assert sorted(round(a, 3) for a, _, _, _ in p.front.hidden_lines) == [-37.5, -32.5, 32.5, 37.5]
    assert p.top.hidden_lines == [] and p.top.hidden_arcs == []
    assert subtract(merge([[0, 5], [4, 9]]), [[2, 3], [8, 12]]) == [[0, 2], [3, 8]]


def test_many_holes_use_a_table():
    d = draw([shape("subtract", "cylinder", [-45 + 6 * i, -20 + 2.5 * i, 0], radius=1, height=20) for i in range(15)])
    assert len(d.pages) == 2 and "BẢNG TỌA ĐỘ (mm)" in texts(d, 1)
    assert texts(d, 1).count("Ø2 xuyên suốt") == 15
    assert "1/2" in texts(d) and "2/2" in texts(d, 1)


@pytest.mark.parametrize("size", ["A4", "A4 ngang", "A3", "A2", "A1", "A0", "auto"])
def test_everything_is_inside_the_frame(size):
    d = draw(size=size, notes="Làm cùn cạnh sắc\nMột yêu cầu rất dài " * 2, names=True)
    page = d.pages[0]
    drawn = [i for i in page.items if i[0] == "line" and i[1] in ("NET_THAY", "NET_KHUAT", "NET_TAM", "KICH_THUOC")]
    for _, _, a, b, c, e in drawn:
        assert MARGIN_LEFT <= min(a, c) and max(a, c) <= page.width - MARGIN
        assert MARGIN <= min(b, e) and max(b, e) <= page.height - MARGIN


def test_missing_fields_give_a_warning():
    d = Drawing(build_model(EXAMPLE), {"title": "x"}, measure)
    assert "Số bản vẽ" in d.warnings[0] and "Tên gọi" not in d.warnings[0]


def test_number_uses_a_comma():
    assert [number(v) for v in (2.5, 10, 0.1 + 0.2, -0.0, 0.0126)] == ["2,5", "10", "0,3", "0", "0,013"]


def test_files(tmp_path):
    d = draw(size="A3")
    pdf, dxf = tmp_path / "bản vẽ.pdf", tmp_path / "bản vẽ.dxf"
    write_pdf(d.pages, str(pdf), "Tấm đế")
    write_dxf(d.pages, str(dxf))
    assert pdf.read_bytes().startswith(b"%PDF")
    doc = ezdxf.readfile(dxf)
    assert not doc.audit().errors
    space = doc.modelspace()
    letters = sum(len(t.replace(" ", "")) for t in texts(d))
    assert len(space.query("HATCH[layer=='CHU']")) >= letters  # outlines: no font needed; marks add to the count
    assert not space.query("TEXT") and dxf.stat().st_size < 1_000_000
    holes = [c for c in space.query("CIRCLE[layer=='NET_THAY']") if c.dxf.radius == pytest.approx(5)]
    assert len(holes) == 4  # diameter 5 at scale 2:1
    xs = sorted(c.dxf.center.x for c in holes)
    assert xs[-1] - xs[0] == pytest.approx(140)
    with pytest.raises(OSError):
        write_pdf(d.pages, str(tmp_path / "none" / "x.pdf"))


def test_dialog_remembers_entries(tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    dialog = DrawingDialog("Tấm", settings=settings)
    dialog.edits["author"].setText("Người vẽ thử")
    dialog.accept()
    again = DrawingDialog("Khác", settings=settings)
    assert again.info()["author"] == "Người vẽ thử" and again.info()["title"] == "Khác"
    assert again.sheet_size() == "auto"


def test_notched_cylinder_and_table_on_a4():
    d = draw([shape("add", "cylinder", [0, 0, 10], radius=15, height=20),
              shape("subtract", "box", [10, 0, 15], length=20, width=6, height=30)])
    assert "R15" in texts(d) or "Ø30" in texts(d)
    d = draw([shape("subtract", "cylinder", [-45 + 6 * i, -20 + 2.5 * i, 0], radius=1, height=20) for i in range(15)],
             size="A4 ngang")
    for page in d.pages:
        assert max(i[4] for i in page.items if i[0] == "line" and i[1] == "KHUNG_TEN") <= page.width
        assert all(i[2] <= page.width - MARGIN for i in page.items if i[0] == "text" and i[5] == 2.5)


def test_overall_size_is_exact_when_an_arc_is_outermost():
    p = draw([shape("add", "cylinder", [49.3, 3.1, 0], radius=17.3, height=10)]).part
    assert p.size[0] == pytest.approx(50 + 49.3 + 17.3, abs=1e-9)


def test_technical_font_has_all_vietnamese_letters():
    from fontTools.ttLib import TTFont
    from app.drawing.writers import FONT_FILE, font_problem
    assert font_problem() == ""
    letters = {unicodedata.normalize("NFC", base + tone) for base in "aăâeêioôơuưyAĂÂEÊIOÔƠUƯY"
               for tone in "\u0300\u0301\u0303\u0309\u0323"} | set("đĐØ×°±,.")
    assert not [c for c in letters if ord(c) not in TTFont(FONT_FILE).getBestCmap()]


def test_lines_end_with_a_long_dash():
    chain = (6.0, 0.75, 0.125, 0.75)
    for length in (8, 20, 33.3, 200):
        dash, *rest = fit_dashes(length, chain)
        count = (length - dash) / (dash + sum(rest))
        assert count == pytest.approx(round(count)) and 2 <= dash <= 10
    assert fit_dashes(3, chain) is None


def test_long_requirements_are_wrapped_not_cut():
    note = "Lỗ ta rô M6 suốt chiều dày, " * 12
    d = draw(notes=note + "\nHết", size="A3")
    shown = " ".join(" ".join(t.split()) for t in d.notes)
    assert shown == " ".join(("1. " + note + " 2. Hết").split())
    assert all(measure(t, 3.5) <= 176 for t in d.notes) and not d.warnings


def test_text_outlines():
    (outline, holes), = text_outlines(0, 0, "O", 3.5)
    assert len(holes) == 1
    assert len(text_outlines(0, 0, "Ế", 3.5)) == 3  # letter and two marks
    points = [p for area, _ in text_outlines(10, 20, "H", 3.5, "center") for p in area]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    assert min(ys) == pytest.approx(20, abs=0.05) and max(ys) == pytest.approx(23.5, abs=0.05)
    assert (min(xs) + max(xs)) / 2 == pytest.approx(10, abs=0.2)


def test_sheet_direction_follows_tcvn_7285():
    for size in ("A4", "A3", "A2", "A1", "A0"):
        page = draw(size=size).pages[0]
        assert (page.width < page.height) == (size == "A4")


def test_landscape_a4_is_optional():
    d = draw(size="A4 ngang")
    assert (d.pages[0].width, d.pages[0].height, d.ratio) == (297, 210, (1, 1))
    assert "A4" in texts(d) and "A4 ngang" not in texts(d)
    assert len(d.warnings) == 1 and "TCVN 7285" in d.warnings[0]


def test_auto_size_never_leaves_tcvn():
    small = [shape("subtract", "box", [30, 0, 0], length=70, width=70, height=30)]
    assert {draw(o).size for o in ([], small, None)} <= {"A4", "A3"}


def test_extension_lines_start_on_the_part():
    p = draw([shape("subtract", "cylinder", [-50, -30, 0], radius=25, height=6)]).part
    assert min(p.zs.values()) >= p.low[0] - 1e-6
