"""Read from the CAD model what a technical drawing needs: views, holes, dimensioned points."""
import math

import numpy as np

from app.gui.snap import Arc, curves_from_model

EPS = 1e-6
DIGITS = 5  # rounding used to compare coordinates (mm)


def key(value):
    return round(float(value), DIGITS) + 0.0


# --- line cleaning ---------------------------------------------------------------
def merge(intervals):
    """Union of intervals."""
    result = []
    for a, b in sorted(intervals):
        if result and a <= result[-1][1] + 1e-5:
            result[-1][1] = max(result[-1][1], b)
        else:
            result.append([a, b])
    return result


def subtract(intervals, cut):
    """Parts of intervals that are not covered by cut. Both must be merged."""
    result = []
    for a, b in intervals:
        for c, d in cut:
            if d <= a or c >= b:
                continue
            if c - a > 1e-4:
                result.append([a, c])
            a = max(a, d)
        if b - a > 1e-4:
            result.append([a, b])
    return result


class View:
    """2D edges of one view: segments (x1, y1, x2, y2) and arcs (cx, cy, r, start, end) in radians."""
    def __init__(self, visible, hidden):
        lines, arcs = _collect(visible)
        hidden_lines, hidden_arcs = _collect(hidden)
        self.lines, self.arcs = _emit_lines(lines), _emit_arcs(arcs)
        # Hidden edges behind visible ones are not drawn (TCVN 8-20: the visible line has priority).
        self.hidden_lines = _emit_lines({k: subtract(v, lines.get(k, [])) for k, v in hidden_lines.items()})
        self.hidden_arcs = _emit_arcs({k: subtract(v, arcs.get(k, [])) for k, v in hidden_arcs.items()})


def _add_line(lines, p, q):
    d = np.array(q, float) - np.array(p, float)
    length = math.hypot(*d)
    if length < 1e-5:
        return
    d /= length
    if d[0] < -1e-7 or (abs(d[0]) <= 1e-7 and d[1] < 0):
        d = -d
    offset = d[0] * p[1] - d[1] * p[0]
    ends = sorted((d @ p, d @ q))
    lines.setdefault((round(d[0], 5) + 0.0, round(d[1], 5) + 0.0, round(offset, 4) + 0.0), []).append(ends)


def _collect(edges):
    lines, arcs = {}, {}
    for edge in edges:
        kind = edge.geom_type.name
        if kind == "CIRCLE":
            c, r = edge.arc_center, edge.radius
            sweep = edge.length / r
            m, s = edge.position_at(0.5), edge.position_at(0)
            middle = math.atan2(m.Y - c.Y, m.X - c.X)
            if sweep > 2 * math.pi - 1e-6:
                parts = [(0.0, 2 * math.pi)]
            else:
                a, b = middle - sweep / 2, middle + sweep / 2
                turn = math.floor(a / (2 * math.pi)) * 2 * math.pi
                a, b = a - turn, b - turn
                parts = [(a, b)] if b <= 2 * math.pi else [(a, 2 * math.pi), (0.0, b - 2 * math.pi)]
            arcs.setdefault((round(c.X, 4) + 0.0, round(c.Y, 4) + 0.0, round(r, 4)), []).extend(parts)
            continue
        if kind == "LINE":
            points = [edge.position_at(0), edge.position_at(1)]
        else:  # a circle seen from the side is a flat spline; a tilted one is an ellipse
            points = [edge.position_at(t) for t in np.linspace(0, 1, 33)]
        points = [np.array([p.X, p.Y]) for p in points]
        for p, q in zip(points, points[1:]):
            _add_line(lines, p, q)
    return {k: merge(v) for k, v in lines.items()}, {k: merge(v) for k, v in arcs.items()}


def _emit_lines(lines):
    result = []
    for (dx, dy, offset), parts in lines.items():
        size = math.hypot(dx, dy)
        dx, dy = dx / size, dy / size
        for a, b in parts:
            result.append((a * dx - offset * dy, a * dy + offset * dx, b * dx - offset * dy, b * dy + offset * dx))
    return result


def _emit_arcs(arcs):
    result = []
    for (cx, cy, r), parts in arcs.items():
        parts = [list(p) for p in parts]
        if len(parts) > 1 and parts[0][0] < 1e-6 and parts[-1][1] > 2 * math.pi - 1e-6:
            parts[-1][1] += parts.pop(0)[1]  # join across angle 0
        result.extend((cx, cy, r, a, b) for a, b in parts)
    return result


# --- features --------------------------------------------------------------------
class Cylinder:
    """A vertical cylindrical face: hole, boss or fillet-like arc."""
    def __init__(self, x, y, radius, z0, z1, hole, sweep):
        self.x, self.y, self.radius, self.z0, self.z1 = x, y, radius, z0, z1
        self.hole, self.sweep = hole, sweep
        self.floor = self.ceiling = False  # material closes the hole below / above

    @property
    def full(self):
        return self.sweep > 2 * math.pi - 1e-4


class Part:
    """All data for the drawing, in model coordinates (mm)."""
    def __init__(self, model):
        if not model.solids():
            raise ValueError("The model has no solid")
        self.curves = curves_from_model(model)
        ends = [p for c in self.curves for p in (c.point(0), c.point(1))]
        for c in self.curves:
            if isinstance(c, Arc):  # exact outermost points, not samples
                tips = [c.foot(c.center + np.array(d, float)) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]
                ends.extend(p for p in tips if p is not None)
        ends = np.array(ends)
        self.low, self.high = ends.min(axis=0), ends.max(axis=0)
        self.size = self.high - self.low
        distance = 10 * float(np.linalg.norm(self.size)) + 1000
        center = tuple((self.low + self.high) / 2)

        def view(direction, up):
            origin = tuple(c + distance * d for c, d in zip(center, direction))
            return View(*model.project_to_viewport(origin, up, center))

        # View coordinates have their origin at the center of the bounding box.
        self.front = view((0, -1, 0), (0, 0, 1))  # x right, z up
        self.top = view((0, 0, 1), (0, 1, 0))     # x right, y up
        self.left = view((-1, 0, 0), (0, 0, 1))   # -y right, z up
        self.isometric = view((-1, -1, 1), (0, 0, 1))
        self.center = np.array(center)
        self.cylinders = self._cylinders(model)
        self._points()

    def _cylinders(self, model):
        from OCP.BRepAdaptor import BRepAdaptor_Surface

        found, flats = {}, []
        for face in model.faces():
            kind = face.geom_type.name
            if kind == "PLANE":
                normal = face.normal_at()
                if abs(normal.Z) > 0.999:
                    box = face.bounding_box()
                    flats.append((key(box.min.Z + box.max.Z) / 2, normal.Z > 0, box.min.X, box.max.X, box.min.Y, box.max.Y))
            elif kind == "CYLINDER":
                # Not face.axis_of_rotation: build123d returns None for some trimmed faces.
                surface = BRepAdaptor_Surface(face.wrapped).Cylinder()
                location, radius = surface.Axis().Location(), surface.Radius()
                ax, ay = location.X(), location.Y()
                zs = [e.position_at(t).Z for e in face.edges() for t in (0, 0.5, 1)]
                z0, z1 = min(zs), max(zs)
                u = face.position_at(0.5, 0.5)
                n = face.normal_at(u)
                hole = n.X * (u.X - ax) + n.Y * (u.Y - ay) < 0
                item = (key(ax), key(ay), key(radius), key(z0), key(z1), hole)
                sweep = max(e.length / radius for e in face.edges() if e.geom_type.name == "CIRCLE") \
                    if any(e.geom_type.name == "CIRCLE" for e in face.edges()) else 0
                found[item] = found.get(item, 0) + sweep
        result = {}
        for (x, y, r, z0, z1, hole), sweep in found.items():
            c = Cylinder(x, y, r, z0, z1, hole, min(sweep, 2 * math.pi))
            tolerance = 1e-3 * r + 1e-4
            for z, up, x0, x1, y0, y1 in flats:
                if x0 > x - r - tolerance and x1 < x + r + tolerance and y0 > y - r - tolerance and y1 < y + r + tolerance:
                    c.floor |= up and abs(z - z0) < 1e-4
                    c.ceiling |= not up and abs(z - z1) < 1e-4
            # One hole through several walls is one hole.
            through = c.full and hole and not c.floor and not c.ceiling
            item = (x, y, r, "through") if through else (x, y, r, z0, z1, hole)
            if item in result:
                result[item].z0, result[item].z1 = min(result[item].z0, z0), max(result[item].z1, z1)
            else:
                result[item] = c
        return sorted(result.values(), key=lambda c: (not c.hole, c.radius, c.x, c.y))

    def _points(self):
        """Coordinates that define the shape, each with the view edge its extension line starts from."""
        self.xs, self.ys, self.zs = {}, {}, {}
        self.corners = {}

        def add(table, value, start):
            value = key(value)
            table[value] = min(start, table.get(value, start))

        arc_ends = set()
        # The depth of a blind hole is written with its diameter; a second dimension is not allowed.
        bottoms = {(c.x, c.y, z) for c in self.cylinders if c.full and c.hole
                   for z, closed in ((c.z0, c.floor), (c.z1, c.ceiling)) if closed}
        for c in self.curves:
            if isinstance(c, Arc):
                if (key(c.center[0]), key(c.center[1]), key(c.center[2])) not in bottoms:
                    add(self.zs, c.center[2], c.samples()[:, 0].min())  # of the real arc, not the full circle
                if not c.closed:
                    arc_ends.update((key(p[0]), key(p[1])) for p in (c.point(0), c.point(1)))
        for c in self.cylinders:
            add(self.xs, c.x, c.y)
            add(self.ys, c.y, c.x)
        for c in self.curves:
            if isinstance(c, Arc) or abs(c.a[2] - c.b[2]) > 1e-5:
                continue
            horizontal, vertical = abs(c.a[1] - c.b[1]) < 1e-5, abs(c.a[0] - c.b[0]) < 1e-5
            for p in (c.a, c.b):
                add(self.zs, p[2], p[0])
                self.corners.setdefault((key(p[0]), key(p[1])), set()).add(key(p[2]))
                # Where an axis-parallel edge meets an arc, the point follows from the arc.
                derived = (key(p[0]), key(p[1])) in arc_ends
                if vertical or not (derived and horizontal):
                    add(self.xs, p[0], p[1])
                if horizontal or not (derived and vertical):
                    add(self.ys, p[1], p[0])
        for table, axis in ((self.xs, 0), (self.ys, 1), (self.zs, 2)):
            for value in (self.low[axis], self.high[axis]):
                if key(value) not in table:  # the outline is an arc here
                    table[key(value)] = float(self.center[1 if axis == 0 else 0])


def number(value):
    """Dimension text: up to 3 decimals, decimal comma (TCVN / ISO)."""
    text = "{:.3f}".format(value).rstrip("0").rstrip(".")
    return ("0" if text in ("-0", "") else text).replace(".", ",")
