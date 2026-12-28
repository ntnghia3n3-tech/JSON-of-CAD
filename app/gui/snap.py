"""Snap a mouse position to exact CAD geometry. Only numpy: no Qt, no VTK.

Points come from the CAD edges (double precision), not from the display mesh.
"""
import math

import numpy as np

ARC_STEPS = 64  # screen search only; the returned point is exact
POINT_KINDS = ("corner", "midpoint", "center")


class Line:
    def __init__(self, a, b):
        self.a, self.b = np.array(a, float), np.array(b, float)
        self.name = "edge"

    def point(self, t):
        return self.a + (self.b - self.a) * t

    def samples(self):
        return np.array([self.a, self.b])

    def nearest_to_ray(self, t, origin, direction):
        """Point on the line closest to the view ray (t: first guess, 0 to 1)."""
        u, w = self.b - self.a, self.a - origin
        uu, ud, dd = u @ u, u @ direction, direction @ direction
        det = uu * dd - ud * ud
        if det > 1e-12 * uu * dd:
            t = (ud * (direction @ w) - dd * (u @ w)) / det
        return self.point(min(1.0, max(0.0, t)))

    def foot(self, p):
        """Foot of the perpendicular from p, or None when it is outside the edge."""
        u = self.b - self.a
        t = ((p - self.a) @ u) / (u @ u)
        return self.point(t) if 0.0 <= t <= 1.0 else None


class Arc:
    """Circle or arc: center + r (cos(angle) x + sin(angle) y), angle from 0 to sweep."""
    def __init__(self, center, radius, x, y, sweep):
        self.center, self.x, self.y = (np.array(v, float) for v in (center, x, y))
        self.radius, self.sweep = float(radius), float(sweep)
        self.name = "circle D={:.3f}".format(2 * self.radius)

    @property
    def closed(self):
        return self.sweep > 2 * math.pi - 1e-6

    def point(self, t):
        angle = t * self.sweep
        return self.center + self.radius * (math.cos(angle) * self.x + math.sin(angle) * self.y)

    def samples(self):
        return np.array([self.point(t) for t in np.linspace(0, 1, ARC_STEPS + 1)])

    def nearest_to_ray(self, t, _origin, _direction):
        return self.point(t)

    def foot(self, p):
        d = p - self.center
        dx, dy = d @ self.x, d @ self.y
        if math.hypot(dx, dy) < 1e-9 * max(1.0, self.radius):
            return None  # on the axis: every point is equally near
        t = (math.atan2(dy, dx) % (2 * math.pi)) / self.sweep
        return self.point(t) if t <= 1.0 else None


class Snap:
    def __init__(self, kind, point, curve=None):
        self.kind, self.point, self.curve = kind, np.array(point, float), curve

    def describe(self):
        name = self.kind
        if isinstance(self.curve, Arc):
            name = "center of " + self.curve.name if self.kind == "center" else "{}, {}".format(name, self.curve.name)
        # + 0.0 turns -0.0 into 0.0
        return "{} ({:.3f}, {:.3f}, {:.3f})".format(name, *(np.round(self.point, 3) + 0.0))


def _xyz(v):
    return np.array([v.X, v.Y, v.Z], float)


def curves_from_model(model):
    """Return Line and Arc objects for the real edges of a build123d model."""
    seen = {}
    for face in model.faces():
        for edge in face.edges():
            seen.setdefault(edge, []).append(face)
    curves = []
    for edge, faces in seen.items():
        if len(faces) < 2:
            continue  # seam of a cylinder: not a real edge
        kind = edge.geom_type.name
        start, end = _xyz(edge.position_at(0)), _xyz(edge.position_at(1))
        if kind == "LINE":
            curves.append(Line(start, end))
        elif kind == "CIRCLE":
            center, radius = _xyz(edge.arc_center), edge.radius
            sweep = edge.length / radius
            x = (start - center) / radius
            v = _xyz(edge.position_at(min(0.5, math.pi / 2 / sweep))) - center
            y = v - (v @ x) * x
            curves.append(Arc(center, radius, x, y / np.linalg.norm(y), sweep))
        else:
            # The JSON format has no shape that gives other curves. Use short lines.
            points = [_xyz(edge.position_at(t)) for t in np.linspace(0, 1, 201)]
            curves.extend(Line(a, b) for a, b in zip(points, points[1:]))
    return curves


class View:
    """Camera: matrix maps world to clip space (-1..1); size is in pixels, y goes up."""
    def __init__(self, matrix, size):
        self.matrix, self.size = np.array(matrix, float), np.array(size, float)

    def project(self, points):
        """Return pixel positions and depth. Points behind the camera become NaN."""
        points = np.atleast_2d(points)
        clip = np.c_[points, np.ones(len(points))] @ self.matrix.T
        w = np.where(clip[:, 3] > 1e-12, clip[:, 3], np.nan)
        ndc = clip[:, :3] / w[:, None]
        return (ndc[:, :2] + 1) / 2 * self.size, ndc[:, 2]

    def ray(self, pixel):
        """Return the near point and the direction to the far point under a pixel."""
        x, y = np.array(pixel, float) / self.size * 2 - 1
        ends = np.linalg.solve(self.matrix, np.array([[x, y, -1, 1], [x, y, 1, 1]], float).T).T
        near, far = ends[:, :3] / ends[:, 3:]
        return near, far - near


class SnapEngine:
    def __init__(self, curves):
        self.curves = curves
        points, starts, ends, owner, t0, t1 = [], [], [], [], [], []
        known = set()

        def add(kind, point, curve):
            key = (kind,) + tuple(np.round(point, 7) + 0.0)
            if key not in known:
                known.add(key)
                points.append(Snap(kind, point, curve))

        for index, curve in enumerate(curves):
            closed = isinstance(curve, Arc) and curve.closed
            if not closed:
                add("corner", curve.point(0), None)
                add("corner", curve.point(1), None)
                add("midpoint", curve.point(0.5), curve)
            if isinstance(curve, Arc):
                add("center", curve.center, curve)
            samples = curve.samples()
            t = np.linspace(0, 1, len(samples))
            starts.append(samples[:-1])
            ends.append(samples[1:])
            t0.append(t[:-1])
            t1.append(t[1:])
            owner.append(np.full(len(samples) - 1, index))
        self.points = points
        self.point_xyz = np.array([p.point for p in points]) if points else np.zeros((0, 3))
        empty = np.zeros((0, 3))
        self.starts = np.concatenate(starts) if starts else empty
        self.ends = np.concatenate(ends) if ends else empty
        self.t0 = np.concatenate(t0) if t0 else np.zeros(0)
        self.t1 = np.concatenate(t1) if t1 else np.zeros(0)
        self.owner = np.concatenate(owner) if owner else np.zeros(0, int)

    @staticmethod
    def _near(view, xyz, pixel, radius):
        """Indexes of points within radius pixels: nearest first, then front to back."""
        if len(xyz) == 0:
            return []
        screen, depth = view.project(xyz)
        distance = np.hypot(*(screen - pixel).T)
        found = np.flatnonzero(distance <= radius)
        return sorted(found, key=lambda i: (round(distance[i] / 2), depth[i]))

    def find(self, view, pixel, visible, first=None, radius=12.0):
        """Best snap at a pixel, or None. visible(point) tells if a point is not hidden.

        Order: corner, midpoint, center; foot of the perpendicular from first; edge.
        """
        pixel = np.array(pixel, float)
        for i in self._near(view, self.point_xyz, pixel, radius):
            if visible(self.point_xyz[i]):
                return self.points[i]
        if len(self.starts) == 0:
            return None
        a, depth_a = view.project(self.starts)
        b, _ = view.project(self.ends)
        d = b - a
        length2 = np.maximum((d * d).sum(axis=1), 1e-12)
        s = np.clip(((pixel - a) * d).sum(axis=1) / length2, 0, 1)
        distance = np.hypot(*(a + d * s[:, None] - pixel).T)
        close = np.flatnonzero(distance <= radius)
        order = sorted(close, key=lambda i: (round(distance[i] / 2), depth_a[i]))
        if first is not None:
            feet = []
            for index in dict.fromkeys(self.owner[i] for i in order):
                foot = self.curves[index].foot(first)
                if foot is not None and np.linalg.norm(foot - first) > 1e-6:
                    feet.append(Snap("perpendicular", foot, self.curves[index]))
            for i in self._near(view, np.array([f.point for f in feet]), pixel, radius):
                if visible(feet[i].point):
                    return feet[i]
        origin, direction = view.ray(pixel)
        tried = set()
        for i in order:
            index = self.owner[i]
            if index in tried:
                continue
            tried.add(index)
            t = self.t0[i] + (self.t1[i] - self.t0[i]) * s[i]
            point = self.curves[index].nearest_to_ray(t, origin, direction)
            if visible(point):
                return Snap("on edge", point, self.curves[index])
        return None


def describe_distance(a, b):
    """Return the distance in mm and a full description of a measurement."""
    delta = b.point - a.point
    distance = float(np.linalg.norm(delta))
    text = "Distance {:.3f} mm (dX {:.3f}, dY {:.3f}, dZ {:.3f}) from {} to {}".format(
        distance, *(np.round(np.abs(delta), 3) + 0.0), a.describe(), b.describe())
    if "surface" in (a.kind, b.kind):
        text += ". Surface points are not snapped: approximate"
    return distance, text
