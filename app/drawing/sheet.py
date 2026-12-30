"""Lay out a technical drawing (Vietnamese text, TCVN / ISO rules, first-angle projection).

The result is a list of Page objects with simple shapes in millimetres on paper
(origin: lower left corner of the sheet). Writers for PDF and DXF are in writers.py.
"""
import math
from datetime import date

from app.drawing.geometry import EPS, Part, key, number

# TCVN 7285:2003 (ISO 5457:1999): A4 only upright, A0 to A3 only landscape.
# ISO 5457:1999/Amd 1:2010 also allows landscape A4; it is offered, but never chosen automatically.
A4_LANDSCAPE = "A4 ngang"
SIZES = {"A4": (210, 297), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841),
         A4_LANDSCAPE: (297, 210)}
SCALES = [(n, 1) for n in (50, 20, 10, 5, 2, 1)] + [(1, n * 10 ** k) for k in range(4) for n in (2, 5, 10)]  # TCVN 7286
# Layer: (line width mm, dash pattern mm, color index for DXF). Line group 0.5 of TCVN 8-24.
LAYERS = {
    "KHUNG": (0.7, None, 7), "NET_THAY": (0.5, None, 7), "NET_KHUAT": (0.25, (3.0, 0.75), 5),
    "NET_TAM": (0.25, (6.0, 0.75, 0.125, 0.75), 1), "KICH_THUOC": (0.25, None, 3), "KHUNG_TEN": (0.35, None, 7),
    "CHU": (0.25, None, 7),
}
FIELDS = [  # name, Vietnamese caption, mandatory in TCVN 3821
    ("title", "Tên gọi", True), ("number", "Số bản vẽ", True), ("owner", "Cơ quan / Chủ sở hữu", True),
    ("author", "Người vẽ", True), ("approver", "Người duyệt", True), ("date", "Ngày ban hành", True),
    ("revision", "Sửa đổi", False), ("material", "Vật liệu", False),
]
MARGIN_LEFT, MARGIN = 20, 10


def block_size(size):
    """Width and height of the title block. 180 mm is too wide for a landscape A4 sheet."""
    return (120, 49) if size == A4_LANDSCAPE else (180, 38)


FIRST_ROW, ROW = 10.0, 7.0  # distance of dimension lines from the view and from each other
ARROW = 3.0
TEXT = 3.5
MAX_DIMENSIONS = 12  # more than this along one direction: use a coordinate table


class Page:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.items = []

    def line(self, layer, x1, y1, x2, y2):
        self.items.append(("line", layer, x1, y1, x2, y2))

    def rect(self, layer, x1, y1, x2, y2):
        for a, b, c, d in ((x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)):
            self.line(layer, a, b, c, d)

    def arc(self, layer, cx, cy, r, start=0.0, end=2 * math.pi):
        self.items.append(("arc", layer, cx, cy, r, start, end))

    def fill(self, layer, points):
        self.items.append(("fill", layer, points))

    def text(self, x, y, text, height=TEXT, align="left", angle=0):
        """align: left, center or right; y is the base line. height: height of capital letters."""
        if text:
            self.items.append(("text", "CHU", x, y, str(text), height, align, angle))


class Drawing:
    """Make the pages. measure(text, height) returns the text width in mm."""
    def __init__(self, model, info, measure, size="auto", notes="", names=False):
        self.part = Part(model)
        self.info = dict(info)
        self.info.setdefault("date", date.today().strftime("%d/%m/%Y"))
        self.measure = measure
        self.requirements = [line.strip() for line in notes.splitlines() if line.strip()]
        self.names = names  # view names are not required by TCVN 8-30 in the normal position
        self.warnings = []
        missing = [caption for name, caption, needed in FIELDS if needed and not self.info.get(name)]
        if missing:
            self.warnings.append("Khung tên còn thiếu mục bắt buộc (TCVN 3821): " + ", ".join(missing))
        self._choose_dimensions()
        self._choose_size(size)
        self.pages = [self._frame()]
        self._draw_views()
        if self.table:
            self._draw_table()
        for index, page in enumerate(self.pages):
            self._title_block(page, index + 1, len(self.pages))

    def _wrap_notes(self, width):
        """Number the requirements and break long ones: their text must never be cut."""
        lines = []
        for i, note in enumerate(self.requirements):
            line = "{}.".format(i + 1)
            for word in note.split():
                if self.measure(line + " " + word, TEXT) > width - 4:
                    lines.append(line)
                    line = "   "
                line += " " + word
            lines.append(line)
        return lines

    # --- content -------------------------------------------------------------------
    def _choose_dimensions(self):
        p = self.part
        self.table = len(p.xs) - 1 > MAX_DIMENSIONS or len(p.ys) - 1 > MAX_DIMENSIONS

        def rows(values, low, high, only_total):
            low, high = key(low), key(high)
            return [high] if only_total else sorted(v for v in values if v - low > 1e-4)

        self.x_rows = rows(p.xs, p.low[0], p.high[0], self.table)
        self.y_rows = rows(p.ys, p.low[1], p.high[1], self.table)
        many = len(p.zs) - 1 > MAX_DIMENSIONS
        self.z_rows = rows(p.zs, p.low[2], p.high[2], many)
        if many:
            self.warnings.append("Quá nhiều mức chiều cao để ghi hết: chỉ ghi chiều cao tổng, xem cột Z trong bảng tọa độ")
            self.table = True
            self.x_rows = [key(p.high[0])]
            self.y_rows = [key(p.high[1])]
        self.groups = {}
        if not self.table:
            for c in p.cylinders:
                self.groups.setdefault(self._label(c), []).append(c)
        self.callouts = [("{}×{}".format(len(g), t) if len(g) > 1 else t, g) for t, g in self.groups.items()]
        self.callout_width = max([self.measure(t, TEXT) + 14 for t, _ in self.callouts], default=0)

    @staticmethod
    def _label(c):
        if not c.full:  # an arc longer than a half circle gets the diameter symbol
            return "R" + number(c.radius) if c.sweep <= math.pi + 1e-4 else "Ø" + number(2 * c.radius)
        text = "Ø" + number(2 * c.radius)
        if not c.hole:
            return text
        if c.floor and c.ceiling:
            return text + " khoang kín"
        if c.floor:
            return text + " sâu " + number(c.z1 - c.z0)
        if c.ceiling:
            return text + " sâu " + number(c.z1 - c.z0) + " từ mặt dưới"
        return text + " xuyên suốt"

    def _short(self, rows, low, scale):
        return any((v - low) * scale < 2 * ARROW + self.measure(number(v - low), TEXT) for v in rows)

    # --- sheet size and scale --------------------------------------------------------
    def _block_height(self, size):
        """Height of the title block with the technical requirements above it."""
        width, height = block_size(size)
        lines = self._wrap_notes(width)
        return height + (6 * (len(lines) + 1) + 4 if lines else 0)

    def _place(self, size, scale):
        """Position of the views for a sheet size and scale, or None if they do not fit."""
        width, height = SIZES[size]
        fw, fh = width - MARGIN_LEFT - MARGIN, height - 2 * MARGIN
        length, depth, tall = (float(v) * scale for v in self.part.size)
        block_w, block_h = block_size(size)[0], self._block_height(size)
        names = 7 if self.names else 0
        left = FIRST_ROW + ROW * max(len(self.y_rows), len(self.z_rows)) + 2
        self_first_x = FIRST_ROW + (9 if self._short(self.y_rows, key(self.part.low[1]), scale) else 0)
        gap = 18 + names
        below = self_first_x + ROW * len(self.x_rows)
        need_w = left + length + 18 + depth + 6
        top_block = max(depth + below, 8.0 * len(self.callouts) + 4)
        need_h = 12 + names + tall + gap + top_block
        right_1 = left + length + max(self.callout_width, 4)
        free_h = fh - block_h - 4
        # The dimensions may stand beside the title block, the diameter texts must end above it.
        texts_h = 12 + names + tall + gap + 8.0 * len(self.callouts) + 4
        limit = left + length + 4 if texts_h <= free_h else right_1
        beside = limit <= fw - block_w - 4 and need_h <= fh
        if need_w > fw or right_1 > fw or not (beside or need_h <= free_h):
            return None
        space_h = (fh if beside and need_h > free_h else free_h) - need_h
        space_w = min(fw - need_w, fw - right_1)
        if beside and need_h > free_h:
            space_w = min(space_w, fw - block_w - 4 - limit)
        x = MARGIN_LEFT + left + min(space_w * 0.35, 30)
        if beside and texts_h <= free_h:
            space_h = min(space_h, free_h - texts_h)
        y = height - MARGIN - 12 - names - min(space_h * 0.35, 20) - tall  # bottom of the front view
        return {"x": x, "front_y": y, "top_y": y - gap - depth, "left_x": x + length + 18 + min(max(space_w, 0) * 0.35, 25),
                "first_x": self_first_x, "bottom": y - gap - top_block, "right": x + length + max(self.callout_width, 4)}

    def _choose_size(self, size):
        def best(name):
            for a, b in SCALES:
                place = self._place(name, a / b)
                if place:
                    return (name, (a, b), place)
            return None

        if size == "auto":
            a4, a3 = best("A4"), best("A3")
            choice = a4 if a4 and (a4[1][0] >= a4[1][1] or not a3) else a3
        else:
            choice = best(size)
        if not choice:
            raise ValueError("Bản vẽ không vừa khổ giấy {}. Hãy chọn khổ lớn hơn.".format(size))
        self.size, self.ratio, self.place = choice
        self.notes = self._wrap_notes(block_size(self.size)[0])
        if self.size == A4_LANDSCAPE:
            self.warnings.append("Khổ A4 nằm ngang theo ISO 5457:1999/Amd 1:2010; TCVN 7285:2003 chỉ cho phép A4 đặt đứng")
        self.scale = self.ratio[0] / self.ratio[1]

    # --- frame -----------------------------------------------------------------------
    def _frame(self):
        """Border, grid reference, centering and trimming marks (TCVN 7285)."""
        w, h = SIZES[self.size]
        page = Page(w, h)
        x0, y0, x1, y1 = MARGIN_LEFT, MARGIN, w - MARGIN, h - MARGIN
        page.rect("KHUNG", x0, y0, x1, y1)
        page.rect("KHUNG_TEN", x0 - 5, y0 - 5, x1 + 5, y1 + 5)
        a4 = self.size.startswith("A4")
        block = x1 - block_size(self.size)[0]
        inner = 0 if w / 2 > block else 10  # do not run into the title block
        for a, b, c, d in ((w / 2, y0 - 5, w / 2, y0 + inner), (w / 2, y1 + 5, w / 2, y1 - 10),
                           (x0 - 5, h / 2, x0 + 10, h / 2), (x1 + 5, h / 2, x1 - 10, h / 2)):
            page.line("KHUNG", a, b, c, d)
        for middle, low, high, horizontal in ((w / 2, x0, x1, True), (h / 2, y0, y1, False)):
            half = round(middle / 50)
            names = [str(i + 1) for i in range(2 * half)] if horizontal else list("ABCDEFGHJKLMNPQRSTUVWXYZ"[:2 * half])
            for i, name in enumerate(names):
                a, b = max(low, middle + (i - half) * 50), min(high, middle + (i + 1 - half) * 50)
                a, b = (low if i == 0 else a), (high if i == 2 * half - 1 else b)
                if not horizontal:
                    a, b = h - b, h - a  # letters go down from the top
                c = (a + b) / 2
                if horizontal:
                    sides = [y1] if a4 else [y0 - 5, y1]
                    for s in sides:
                        page.text(c, s + 0.75, name, 3.5, "center")
                        if i:
                            page.line("KHUNG_TEN", a, s, a, s + 5)
                else:
                    sides = [x1] if a4 else [x0 - 5, x1]
                    for s in sides:
                        page.text(s + 2.5, c - 1.75, name, 3.5, "center")
                        if i:
                            page.line("KHUNG_TEN", s, b, s + 5, b)
        for sx, cx in ((1, 0), (-1, w)):
            for sy, cy in ((1, 0), (-1, h)):
                for a, b in ((10, 5), (5, 10)):
                    page.fill("KHUNG_TEN", [(cx, cy), (cx + sx * a, cy), (cx + sx * a, cy + sy * b), (cx, cy + sy * b)])
        # The marks must not cover the grid reference.
        page.items = [i for i in page.items if i[0] == "fill"] + [i for i in page.items if i[0] != "fill"]
        return page

    def _fit(self, page, x, y, text, height, width, align="left"):
        """Text made smaller to fit a cell, in the heights of TCVN 7284."""
        for h in [v for v in (7, 5, 3.5, 2.5, 1.8) if v <= height]:
            if self.measure(text, h) <= width:
                break
        else:
            while text and self.measure(text + "...", h) > width:
                text = text[:-1]
            text += "..."
            self.warnings.append("Nội dung quá dài so với ô khung tên, đã cắt bớt: " + text)
        page.text(x, y, text, h, align)

    def _title_block(self, page, sheet, sheets):
        """Data fields of TCVN 3821 (ISO 7200); scale, size and projection in the row above."""
        block_w, block_h = block_size(self.size)
        x0, y0 = page.width - MARGIN - block_w, MARGIN
        value = {name: self.info.get(name, "") for name, _, _ in FIELDS}
        caption = {name: text for name, text, _ in FIELDS}

        def cell(x, y, w, h, title, text="", height=3.5):
            page.rect("KHUNG_TEN", x0 + x, y0 + y, x0 + x + w, y0 + y + h)
            page.text(x0 + x + 1, y0 + y + h - 2.8, title, 1.8)
            if text:
                self._fit(page, x0 + x + w / 2, y0 + y + (h - 2.8 - min(height, 3.5)) / 2, text, height, w - 2, "center")

        ratio, sheet_text = "{}:{}".format(*self.ratio), "{}/{}".format(sheet, sheets)
        projection = "Phép chiếu góc thứ nhất"
        size = self.size.split()[0]
        if self.size == A4_LANDSCAPE:
            cell(0, 40, 60, 9, caption["material"], value["material"])
            cell(60, 40, 60, 9, projection)
            cell(0, 31, 22, 9, "Tỉ lệ", ratio)
            cell(22, 31, 20, 9, "Khổ giấy", size)
            cell(42, 31, 18, 9, "Đơn vị", "mm")
            cell(60, 31, 60, 9, "Loại tài liệu", "Bản vẽ chi tiết")
            cell(0, 22, 60, 9, caption["author"], value["author"])
            cell(60, 22, 60, 9, caption["approver"], value["approver"])
            cell(0, 9, 60, 13, caption["owner"], value["owner"])
            cell(60, 9, 60, 13, caption["title"], value["title"], 5)
            cell(0, 0, 44, 9, caption["number"], value["number"])
            cell(44, 0, 30, 9, caption["date"], value["date"])
            cell(74, 0, 16, 9, caption["revision"], value["revision"])
            cell(90, 0, 15, 9, "Ngôn ngữ", "vi")
            cell(105, 0, 15, 9, "Tờ", sheet_text)
            cx, cy = x0 + 101, y0 + 44.4
        else:
            cell(0, 28, 62, 10, caption["material"], value["material"])
            cell(62, 28, 24, 10, "Tỉ lệ", ratio)
            cell(86, 28, 20, 10, "Khổ giấy", size)
            cell(106, 28, 20, 10, "Đơn vị", "mm")
            cell(126, 28, 54, 10, projection)
            cell(0, 18, 48, 10, caption["author"], value["author"])
            cell(48, 18, 48, 10, caption["approver"], value["approver"])
            cell(96, 18, 46, 10, "Loại tài liệu", "Bản vẽ chi tiết")
            cell(142, 18, 38, 10, caption["date"], value["date"])
            cell(0, 0, 62, 18, caption["owner"], value["owner"])
            cell(62, 0, 64, 18, caption["title"], value["title"], 5)
            cell(126, 9, 54, 9, caption["number"], value["number"])
            cell(126, 0, 18, 9, caption["revision"], value["revision"])
            cell(144, 0, 18, 9, "Ngôn ngữ", "vi")
            cell(162, 0, 18, 9, "Tờ", sheet_text)
            cx, cy = x0 + 162, y0 + 32.6
        page.rect("KHUNG", x0, y0, x0 + block_w, y0 + block_h)
        # Symbol of first-angle projection (TCVN 7582-2): the cone on the left, its left view on the right.
        for a, b, c, d in ((-5, -1.5, -5, 1.5), (5, -3, 5, 3), (-5, 1.5, 5, 3), (-5, -1.5, 5, -3)):
            page.line("NET_THAY", cx + a, cy + b, cx + c, cy + d)
        page.line("NET_TAM", cx - 7, cy, cx + 7, cy)
        ox = cx + 12.5
        page.arc("NET_THAY", ox, cy, 1.5)
        page.arc("NET_THAY", ox, cy, 3)
        page.line("NET_TAM", ox - 4.5, cy, ox + 4.5, cy)
        page.line("NET_TAM", ox, cy - 4, ox, cy + 4)
        if self.notes and sheet == 1:
            y = y0 + self._block_height(self.size) - 4
            page.text(x0 + 2, y - 2, "YÊU CẦU KỸ THUẬT", 3.5)
            for i, line in enumerate(self.notes):
                self._fit(page, x0 + 2, y - 2 - 6 * (i + 1), line, TEXT, block_w - 4)

    # --- views -----------------------------------------------------------------------
    def _view(self, page, view, cx, cy, scale, hidden=True):
        """Draw a view with its center at (cx, cy)."""
        if hidden:
            for a, b, c, d in view.hidden_lines:
                page.line("NET_KHUAT", cx + a * scale, cy + b * scale, cx + c * scale, cy + d * scale)
            for x, y, r, a, b in view.hidden_arcs:
                page.arc("NET_KHUAT", cx + x * scale, cy + y * scale, r * scale, a, b)
        for a, b, c, d in view.lines:
            page.line("NET_THAY", cx + a * scale, cy + b * scale, cx + c * scale, cy + d * scale)
        for x, y, r, a, b in view.arcs:
            page.arc("NET_THAY", cx + x * scale, cy + y * scale, r * scale, a, b)

    def _draw_views(self):
        page, part, s, at = self.pages[0], self.part, self.scale, self.place
        length, depth, tall = (float(v) * s for v in part.size)
        x, fy, ty, lx = at["x"], at["front_y"], at["top_y"], at["left_x"]
        self._view(page, part.front, x + length / 2, fy + tall / 2, s)
        self._view(page, part.top, x + length / 2, ty + depth / 2, s)
        self._view(page, part.left, lx + depth / 2, fy + tall / 2, s)
        self.px = lambda v: x + (v - part.low[0]) * s
        self.py = lambda v: ty + (v - part.low[1]) * s
        pz = lambda v: fy + (v - part.low[2]) * s
        left_y = lambda v: lx + (part.high[1] - v) * s
        self._center_lines(page, pz, left_y)

        for i, v in enumerate(self.x_rows):
            self._horizontal(page, self.px(part.low[0]), self.px(v), ty - at["first_x"] - ROW * i,
                             self.py(part.xs[key(part.low[0])]), self.py(part.xs[v]), v - key(part.low[0]))
        for i, v in enumerate(self.y_rows):
            self._vertical(page, self.py(part.low[1]), self.py(v), x - FIRST_ROW - ROW * i,
                           self.px(part.ys[key(part.low[1])]), self.px(part.ys[v]), v - key(part.low[1]))
        for i, v in enumerate(self.z_rows):
            self._vertical(page, pz(part.low[2]), pz(v), x - FIRST_ROW - ROW * i,
                           self.px(part.zs[key(part.low[2])]), self.px(part.zs[v]), v - key(part.low[2]))
        self._draw_callouts(page, x + length + 9, ty + depth)
        if self.names:
            page.text(x + length / 2, fy + tall + 5, "HÌNH CHIẾU ĐỨNG", 3.5, "center")
            page.text(lx + depth / 2, fy + tall + 5, "HÌNH CHIẾU CẠNH", 3.5, "center")
            page.text(x + length / 2, ty + depth + 5, "HÌNH CHIẾU BẰNG", 3.5, "center")
        self._draw_isometric(page, fy)

    def _center_lines(self, page, pz, left_y):
        front, side = {}, {}
        for c in self.part.cylinders:
            x, y, r = self.px(c.x), self.py(c.y), c.radius * self.scale
            reach = r + 3 if c.sweep >= math.pi - 1e-3 else 2
            page.line("NET_TAM", x - reach, y, x + reach, y)
            page.line("NET_TAM", x, y - reach, x, y + reach)
            if c.full:
                for table, at in ((front, key(c.x)), (side, key(c.y))):
                    a, b = table.get(at, (c.z0, c.z1))
                    table[at] = (min(a, c.z0), max(b, c.z1))
        for v, (a, b) in front.items():
            page.line("NET_TAM", self.px(v), pz(a) - 3, self.px(v), pz(b) + 3)
        for v, (a, b) in side.items():
            page.line("NET_TAM", left_y(v), pz(a) - 3, left_y(v), pz(b) + 3)

    def _arrow(self, page, x, y, dx, dy):
        """Closed filled arrow with its tip at (x, y), pointing along (dx, dy)."""
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        bx, by, half = x - ARROW * dx, y - ARROW * dy, ARROW / 6
        page.fill("KICH_THUOC", [(x, y), (bx - half * dy, by + half * dx), (bx + half * dy, by - half * dx)])

    def _horizontal(self, page, a, b, y, start_a, start_b, value):
        text = number(value)
        width = self.measure(text, TEXT)
        for x, start in ((a, start_a), (b, start_b)):
            page.line("KICH_THUOC", x, start - 1, x, y - 2)
        if b - a >= width + 2 * ARROW:
            page.line("KICH_THUOC", a, y, b, y)
            self._arrow(page, a, y, -1, 0)
            self._arrow(page, b, y, 1, 0)
            page.text((a + b) / 2, y + 1, text, TEXT, "center")
        else:  # arrows from outside, text beside the common origin
            page.line("KICH_THUOC", a - ARROW - 2 - width, y, b + ARROW + 2, y)
            self._arrow(page, a, y, 1, 0)
            self._arrow(page, b, y, -1, 0)
            page.text(a - ARROW - 1, y + 1, text, TEXT, "right")

    def _vertical(self, page, a, b, x, start_a, start_b, value):
        text = number(value)
        width = self.measure(text, TEXT)
        for y, start in ((a, start_a), (b, start_b)):
            page.line("KICH_THUOC", start - 1, y, x - 2, y)
        if b - a >= width + 2 * ARROW:
            page.line("KICH_THUOC", x, a, x, b)
            self._arrow(page, x, a, 0, -1)
            self._arrow(page, x, b, 0, 1)
            page.text(x - 1, (a + b) / 2, text, TEXT, "center", 90)
        else:
            page.line("KICH_THUOC", x, a - ARROW - 2 - width, x, b + ARROW + 2)
            self._arrow(page, x, a, 0, 1)
            self._arrow(page, x, b, 0, -1)
            page.text(x - 1, a - ARROW - 1, text, TEXT, "right", 90)

    def _draw_callouts(self, page, x, top):
        """Diameters and radii on leader lines, one text for equal holes."""
        chosen = [(text, max(group, key=lambda c: (c.x, c.y))) for text, group in self.callouts]
        chosen.sort(key=lambda item: -item[1].y)
        for i, (text, c) in enumerate(chosen):
            y = top - 3 - 8.0 * i
            cx, cy, r = self.px(c.x), self.py(c.y), c.radius * self.scale
            page.line("KICH_THUOC", x, y, x + self.measure(text, TEXT) + 1, y)
            page.text(x + 0.5, y + 1, text, TEXT)
            tx, ty = self._leader_tip(c, x, y, cx, cy, r)
            page.line("KICH_THUOC", x, y, tx, ty)
            if math.hypot(x - tx, y - ty) > EPS:
                self._arrow(page, tx, ty, tx - x, ty - y)

    def _leader_tip(self, c, x, y, cx, cy, r):
        """Point of the drawn arc that is best seen from the text."""
        angles = [a + (b - a) * t / 16 for px, py, pr, a, b in self.part.top.arcs + self.part.top.hidden_arcs
                  if abs(px + self.part.center[0] - c.x) < 1e-3 and abs(py + self.part.center[1] - c.y) < 1e-3
                  and abs(pr - c.radius) < 1e-3 for t in range(17)]
        target = math.atan2(y - cy, x - cx)
        if c.full or not angles:
            angle = target
        else:
            angle = min(angles, key=lambda a: abs(math.remainder(a - target, 2 * math.pi)))
        return cx + r * math.cos(angle), cy + r * math.sin(angle)

    def _draw_isometric(self, page, front_y):
        """Isometric view in the free space, if there is any."""
        view = self.part.isometric
        points = [(x, y) for l in view.lines for x, y in (l[:2], l[2:])]
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        right, floor = page.width - MARGIN - 12, MARGIN + self._block_height(self.size) + 5
        length, depth = (float(v) * self.scale for v in self.part.size[:2])
        spaces = [(self.place["right"] + 6, floor, right, front_y - 10),
                  # beside the top view, below the diameter texts
                  (self.place["x"] + length + 8, floor, right,
                   min(front_y - 10, self.place["top_y"] + depth - 8.0 * len(self.callouts) - 4)),
                  (MARGIN_LEFT + 12, floor, right, self.place["bottom"] - 8)]
        best = None
        for x0, y0, x1, y1 in spaces:
            for a, b in SCALES:
                k = a / b
                if k <= self.scale and w * k <= x1 - x0 and h * k <= y1 - y0 - 6:
                    if best is None or k > best[0]:
                        best = (k, (a, b), x0, y0, x1, y1)
                    break
        if best is None or max(w, h) * best[0] < 15:
            self.warnings.append("Không đủ chỗ cho hình chiếu trục đo, đã bỏ qua. Chọn khổ giấy lớn hơn nếu cần.")
            return
        k, ratio, x0, y0, x1, y1 = best
        cx, cy = (x0 + x1) / 2, (y0 + y1 - 6) / 2
        self._view(page, view, cx - (max(xs) + min(xs)) / 2 * k, cy - (max(ys) + min(ys)) / 2 * k, k, hidden=False)
        if ratio != self.ratio:
            page.text(cx, cy + h * k / 2 + 3, "TỈ LỆ {}:{}".format(*ratio), 3.5, "center")

    # --- coordinate table --------------------------------------------------------------
    def _draw_table(self):
        """Numbered points on the top view and their coordinates on extra sheets."""
        part, first = self.part, self.pages[0]
        ox, oy, oz = (key(v) for v in part.low)
        rows = []
        for c in part.cylinders:
            kind = ("Lỗ" if c.hole else "Trụ") if c.full else "Cung"
            rows.append((kind, c.x, c.y, (c.z0, c.z1), self._label(c)))
        for (x, y), zs in sorted(part.corners.items()):
            rows.append(("Đỉnh", x, y, (min(zs), max(zs)), ""))
        marks = {}  # points at the same place share one mark, outside the largest circle
        for i, (_, x, y, _, _) in enumerate(rows):
            radius = max([c.radius for c in part.cylinders if (c.x, c.y) == (x, y)], default=0)
            marks.setdefault((x, y, radius), []).append(str(i + 1))
        for (x, y, radius), names in marks.items():
            shift = radius * self.scale * math.sqrt(0.5) + 0.8
            first.text(self.px(x) + shift, self.py(y) + shift, ", ".join(names), 2.5)
        columns = [("STT", 12), ("Loại", 16), ("X", 24), ("Y", 24), ("Z", 34), ("Kích thước", 50)]
        narrow = self.size == A4_LANDSCAPE  # the table stands beside the title block and uses the full height
        if narrow:
            columns = [(name, w) for (name, _), w in zip(columns, (10, 14, 20, 20, 28, 40))]
        width = sum(w for _, w in columns)
        w, h = SIZES[self.size]
        top = h - MARGIN - 22
        per_column = int((top - MARGIN - (11 if narrow else block_size(self.size)[1] + 6)) // 6) - 1
        across = max(1, int((w - MARGIN_LEFT - MARGIN - 14 + 8) // (width + 8)))
        index = 0
        while index < len(rows):
            page = self._frame()
            self.pages.append(page)
            page.text(MARGIN_LEFT + 12, h - MARGIN - 13, "BẢNG TỌA ĐỘ (mm)", 5)
            page.text(MARGIN_LEFT + 12, h - MARGIN - 19,
                      "Gốc tọa độ: góc dưới bên trái của khung bao trên hình chiếu bằng; Z tính từ mặt đáy.", 2.5)
            for block in range(across):
                part_rows = rows[index:index + per_column]
                if not part_rows:
                    break
                x0 = MARGIN_LEFT + 12 + block * (width + 8)
                bottom = top - 6 * (len(part_rows) + 1)
                x = x0
                for title, cw in columns:
                    page.rect("KHUNG_TEN", x, bottom, x + cw, top)
                    page.text(x + cw / 2, top - 4.5, title, 3.5, "center")
                    x += cw
                for j, (kind, px, py, zs, label) in enumerate(part_rows):
                    y = top - 6 * (j + 1)
                    page.line("KHUNG_TEN", x0, y, x0 + width, y)
                    z = number(zs[0] - oz) if zs[0] == zs[1] else "{} ... {}".format(number(zs[0] - oz), number(zs[1] - oz))
                    x = x0
                    for value, (_, cw) in zip((str(index + j + 1), kind, number(px - ox), number(py - oy), z, label), columns):
                        self._fit(page, x + cw / 2, y - 4.4, value, 2.5, cw - 1, "center")
                        x += cw
                index += len(part_rows)
        self.warnings.append("Có nhiều điểm cần ghi kích thước: đã dùng bảng tọa độ ở tờ 2 trở đi ({} điểm)".format(len(rows)))
