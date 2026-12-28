"""Write drawing pages to PDF (Qt) and DXF (ezdxf). All sizes are in millimetres on paper."""
import math
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QPageLayout, QPageSize, QPainter,
                           QPainterPath, QPdfWriter, QPen, QPolygonF, QTransform)

from app.drawing.sheet import LAYERS

FONT_FILE = Path(__file__).resolve().parent / "fonts" / "osifont-lgpl3fe.ttf"  # ISO 3098 letters
FALLBACK_FONTS = ("Arial", "Liberation Sans", "DejaVu Sans")  # all have Vietnamese letters
FONT_PIXELS = 200


@lru_cache(maxsize=1)
def _font():
    number = QFontDatabase.addApplicationFont(str(FONT_FILE))
    names = QFontDatabase.applicationFontFamilies(number) if number >= 0 else []
    if names:
        family = names[0]
    else:
        installed = set(QFontDatabase.families())
        family = next((f for f in FALLBACK_FONTS if f in installed), FALLBACK_FONTS[0])
    font = QFont(family)
    font.setPixelSize(FONT_PIXELS)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    metrics = QFontMetricsF(font)
    return font, metrics, metrics.capHeight()


def font_problem():
    """Warning text if the technical font could not be used, else an empty string."""
    family = _font()[0].family()
    return "" if family == "osifont" else "Không nạp được phông {}: bản vẽ dùng {}, không đúng ISO 3098".format(
        FONT_FILE.name, family)


def fit_dashes(length, dashes):
    """Stretch the long dash so that a line starts and ends with one (ISO 128-20). None: solid line."""
    rest = sum(dashes[1:])
    count = max(1, round((length - dashes[0]) / sum(dashes)))
    dash = (length - count * rest) / (count + 1)
    return (dash,) + tuple(dashes[1:]) if dash >= dashes[0] / 3 else None


def measure(text, height):
    """Width of a text in mm for a given height of capital letters."""
    _, metrics, cap = _font()
    return metrics.horizontalAdvance(text) * height / cap


def _deliver(write, filename):
    """Write to a temporary file first, then copy: a locked or bad target raises OSError."""
    with tempfile.TemporaryDirectory(suffix="-json-of-cad") as folder:
        temporary = Path(folder) / ("drawing" + Path(filename).suffix)
        write(str(temporary))
        if not temporary.is_file() or temporary.stat().st_size == 0:
            raise RuntimeError("Could not write {}".format(filename))
        shutil.copyfile(temporary, filename)


def write_pdf(pages, filename, title=""):
    _deliver(lambda name: _pdf(pages, name, title), filename)


def _pdf(pages, name, title):
    font, _, cap = _font()
    writer = QPdfWriter(name)
    writer.setResolution(1200)
    writer.setTitle(title)
    writer.setCreator("JSON of CAD")

    def set_page(page):
        size = QPageSize(QSizeF(page.width, page.height), QPageSize.Unit.Millimeter, "", QPageSize.SizeMatchPolicy.ExactMatch)
        writer.setPageLayout(QPageLayout(size, QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))

    set_page(pages[0])
    painter = QPainter()
    if not painter.begin(writer):
        raise RuntimeError("Could not start the PDF writer")
    try:
        for index, page in enumerate(pages):
            if index:
                set_page(page)
                if not writer.newPage():
                    raise RuntimeError("Could not add a PDF page")
            k = writer.resolution() / 25.4
            height = page.height
            for item in page.items:
                kind, layer = item[:2]
                width, dashes, _ = LAYERS[layer]
                painter.resetTransform()
                painter.scale(k, k)
                if kind == "text":
                    _, _, x, y, text, h, align, angle = item
                    painter.setFont(font)
                    painter.setPen(QColor(0, 0, 0))
                    painter.translate(x, height - y)
                    painter.rotate(-angle)
                    painter.translate(-measure(text, h) * {"left": 0, "center": 0.5, "right": 1}[align], 0)
                    painter.scale(h / cap, h / cap)
                    painter.drawText(QPointF(0, 0), text)
                    continue
                if kind == "fill":
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(QColor(0, 0, 0)))
                    painter.drawPolygon(QPolygonF([QPointF(x, height - y) for x, y in item[2]]))
                    continue
                pen = QPen(QColor(0, 0, 0), width)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap if dashes else Qt.PenCapStyle.RoundCap)
                if dashes and kind == "line":
                    dashes = fit_dashes(math.hypot(item[4] - item[2], item[5] - item[3]), dashes)
                if dashes:
                    pen.setDashPattern([d / width for d in dashes])
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                if kind == "line":
                    _, _, a, b, c, d = item
                    painter.drawLine(QPointF(a, height - b), QPointF(c, height - d))
                else:
                    _, _, cx, cy, r, start, end = item
                    box = QRectF(cx - r, height - cy - r, 2 * r, 2 * r)
                    if end - start > 2 * math.pi - 1e-6:
                        painter.drawEllipse(box)
                    else:
                        painter.drawArc(box, round(math.degrees(start) * 16), round(math.degrees(end - start) * 16))
    finally:
        painter.end()


def _thin_out(points, tolerance=0.15):
    """Drop points of a closed outline that are within tolerance of the line between others."""
    def keep(first, last):
        a, b = ring[first], ring[last]
        dx, dy = b.x() - a.x(), b.y() - a.y()
        length = math.hypot(dx, dy)
        worst, index = tolerance, None
        for i in range(first + 1, last):
            px, py = ring[i].x() - a.x(), ring[i].y() - a.y()
            distance = abs(dx * py - dy * px) / length if length > 1e-9 else math.hypot(px, py)
            if distance > worst:
                worst, index = distance, i
        return [] if index is None else keep(first, index) + [ring[index]] + keep(index, last)

    ring = points + points[:1]
    return points[:1] + keep(0, len(points)) if len(points) > 3 else points


def text_outlines(x, y, text, height, align="left", angle=0):
    """Filled areas of a text in mm: a list of (outline, [holes]), each a list of points."""
    font, _, cap = _font()
    path = QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    path.addText(0, 0, font, text)
    path = path.simplified()  # join overlapping strokes, or they would cut holes
    # Outlines are made in units of 1/60 letter height.
    size = 60 / cap
    polygons = path.toSubpathPolygons(QTransform.fromScale(size, size))
    place = QTransform()
    place.translate(x, y)
    place.rotate(angle)
    place.translate(-measure(text, height) * {"left": 0, "center": 0.5, "right": 1}[align], 0)
    place.scale(height / 60, -height / 60)  # Qt has y down

    def points(polygon):
        result = []
        for p in polygon:
            if not result or math.hypot(p.x() - result[-1].x(), p.y() - result[-1].y()) > 0.1:
                result.append(p)
        if len(result) > 1 and math.hypot(result[0].x() - result[-1].x(), result[0].y() - result[-1].y()) <= 0.1:
            result.pop()  # the last point repeats the first
        return [(round(q.x(), 4), round(q.y(), 4)) for q in map(place.map, _thin_out(result))]

    def area(polygon):
        box = polygon.boundingRect()
        return box.width() * box.height()

    areas = []
    for polygon in sorted(polygons, key=area, reverse=True):
        outline = points(polygon)
        if len(outline) < 3:
            continue
        inside = [item for item in areas if item[0].boundingRect().contains(polygon.boundingRect())
                  and item[0].containsPoint(polygon.first(), Qt.FillRule.OddEvenFill)]
        if inside:
            inside[-1][2].append(outline)
        else:
            areas.append((polygon, outline, []))
    return [(outline, holes) for _, outline, holes in areas]


def write_dxf(pages, filename):
    _deliver(lambda name: _dxf(pages, name), filename)


def _dxf(pages, name):
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    doc.header["$LTSCALE"] = 1
    doc.header["$LWDISPLAY"] = 1
    for layer, (width, dashes, color) in LAYERS.items():
        attributes = {"color": color, "lineweight": round(width * 100)}
        if dashes:
            pattern = [sum(dashes)] + [d if i % 2 == 0 else -d for i, d in enumerate(dashes)]
            # Standard names, because some CAD programs only know these.
            linetype = {"NET_KHUAT": "HIDDEN2", "NET_TAM": "CENTER2"}[layer]
            doc.linetypes.add(linetype, pattern)
            attributes["linetype"] = linetype
        doc.layers.add(layer, **attributes)
    space = doc.modelspace()
    shift = 0  # sheets stand side by side
    for page in pages:
        for item in page.items:
            kind, layer = item[:2]
            attributes = {"layer": layer}
            if kind == "line":
                _, _, a, b, c, d = item
                space.add_line((a + shift, b), (c + shift, d), attributes)
            elif kind == "arc":
                _, _, cx, cy, r, start, end = item
                if end - start > 2 * math.pi - 1e-6:
                    space.add_circle((cx + shift, cy), r, attributes)
                else:
                    space.add_arc((cx + shift, cy), r, math.degrees(start), math.degrees(end), dxfattribs=attributes)
            elif kind == "fill":
                points = [(x + shift, y) for x, y in item[2]]
                space.add_solid(points if len(points) == 3 else [points[0], points[1], points[3], points[2]], attributes)
            else:
                # Filled outlines instead of TEXT: other computers have no ISO 3098 font with
                # Vietnamese letters, and CAD programs would show wrong or missing letters.
                _, _, x, y, text, h, align, angle = item
                # One hatch per letter: some CAD programs fill a whole line of text wrongly.
                for outline, holes in text_outlines(x + shift, y, text, h, align, angle):
                    hatch = space.add_hatch(color=256, dxfattribs=attributes)
                    for points in [outline] + holes:
                        hatch.paths.add_polyline_path(points, is_closed=True)
        shift += page.width + 20
    doc.saveas(name)
