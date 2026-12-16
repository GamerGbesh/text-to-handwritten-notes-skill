"""Freehand tables, plots and Bode plots for handnotes.Renderer.

Everything is drawn with `free()`: one pen stroke with slow drift, a little
tremor and changing pressure. No grid is drawn unless the block says `grid: yes`.
Axes are ruled (`axes: freehand` to change); the diagram itself is freehand unless
it says `ruler: yes`.
"""
import ast
import math
import operator
import re

import numpy as np
from PIL import Image, ImageDraw


class SketchError(ValueError):
    """A diagram block the user has to fix (shown as a short message)."""


# ------------------------------------------------------------------ parsing

def _implicit_mul(src):
    s = src.replace("^", "**").replace("−", "-").replace("·", "*")
    s = re.sub(r"(?<![A-Za-z_])(\d+\.?\d*|\.\d+)\s*(?=[A-Za-z(])(?![eE][+-]?\d)", r"\1*", s)
    s = re.sub(r"\)\s*(?=[\w(])", ")*", s)
    return re.sub(r"(?<![A-Za-z])([sxt])\s*(?=\()", r"\1*", s)


class Rational:
    """num/den polynomials in s, so `20(s+2)/((s+1)(s+10))` can be read as typed."""

    def __init__(self, n, d=(1.0,)):
        self.n, self.d = np.atleast_1d(np.asarray(n, float)), np.atleast_1d(np.asarray(d, float))

    def __add__(self, o):
        return Rational(np.polyadd(np.polymul(self.n, o.d), np.polymul(o.n, self.d)), np.polymul(self.d, o.d))

    def __neg__(self):
        return Rational(-self.n, self.d)

    def __sub__(self, o):
        return self + (-o)

    def __mul__(self, o):
        return Rational(np.polymul(self.n, o.n), np.polymul(self.d, o.d))

    def __truediv__(self, o):
        if not np.any(o.n):
            raise SketchError("division by zero in tf")
        return Rational(np.polymul(self.n, o.d), np.polymul(self.d, o.n))


def parse_tf(src):
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return Rational([n.value])
        if isinstance(n, ast.Name) and n.id == "s":
            return Rational([1, 0])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Pow):
                if not (isinstance(n.right, ast.Constant) and type(n.right.value) is int and 0 <= n.right.value <= 12):
                    raise SketchError("powers of s must be whole numbers from 0 to 12")
                out, b = Rational([1]), ev(n.left)
                for _ in range(n.right.value):
                    out = out * b
                return out
            op = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                  ast.Div: operator.truediv}.get(type(n.op))
            if op:
                return op(ev(n.left), ev(n.right))
        raise SketchError(f"cannot read tf: {src}")
    try:
        g = ev(ast.parse(_implicit_mul(src), mode="eval"))
    except SyntaxError:
        raise SketchError(f"cannot read tf: {src}") from None
    if not np.any(g.n):
        raise SketchError("tf is zero")
    return g


FUNCS = {"sin": np.sin, "cos": np.cos, "tan": np.tan, "atan": np.arctan, "exp": np.exp, "sqrt": np.sqrt,
         "ln": np.log, "log": np.log10, "log10": np.log10, "abs": np.abs}


def parse_fn(src, var="x"):
    """y = f(x) from a small safe grammar (no eval)."""
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Pow: operator.pow}
    src = re.sub(r"^\s*[yr]\s*=", "", src)
    if var == "t":
        src = re.sub(r"\\?theta|\u03b8", "t", src)

    def ev(n, x):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in (var, "pi", "e"):
            return {var: x, "pi": math.pi, "e": math.e}[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -ev(n.operand, x) if isinstance(n.op, ast.USub) else ev(n.operand, x)
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return ops[type(n.op)](ev(n.left, x), ev(n.right, x))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and len(n.args) == 1:
            return FUNCS[n.func.id](ev(n.args[0], x))
        raise SketchError(f"cannot read curve: {src}")
    try:
        tree = ast.parse(_implicit_mul(src).strip(), mode="eval").body
    except SyntaxError:
        raise SketchError(f"cannot read curve: {src}") from None

    def f(x):
        with np.errstate(all="ignore"):
            return np.broadcast_to(np.asarray(ev(tree, x), float), x.shape)
    f(np.array([1.0]))  # report a bad formula now
    return f


class Spec(dict):
    """key -> list of values, plus .pairs in the order they were written."""

    def __init__(self):
        super().__init__()
        self.pairs = []


COMMON = ("ruler", "grid", "axes")


def parse_spec(lines):
    spec = Spec()
    for ln in lines:
        if not ln.strip():
            continue
        k, sep, v = ln.partition(":")
        if not sep:
            raise SketchError(f"expected 'key: value', got: {ln.strip()}")
        spec.setdefault(k.strip().lower(), []).append(v.strip())
        spec.pairs.append((k.strip().lower(), v.strip()))
    return spec


def _check(spec, allowed):
    allowed = tuple(dict.fromkeys(tuple(allowed) + COMMON))
    bad = sorted(set(spec) - set(allowed))
    if bad:
        raise SketchError(f"unknown key {', '.join(bad)} (use: {', '.join(allowed)})")


def _num(s):
    try:
        v = float(s)
    except ValueError:
        raise SketchError(f"not a number: {s}") from None
    if not math.isfinite(v):
        raise SketchError(f"not a number: {s}")
    return v


def _range(s):
    p = re.split(r"\.\.|\s+to\s+|[\s,]+", s.strip())
    if len(p) != 2 or _num(p[0]) >= _num(p[1]):
        raise SketchError(f"a range needs low then high, like 0.1 1000: {s}")
    return _num(p[0]), _num(p[1])


def _points(s):
    pts = [(_num(a), _num(b)) for a, b in re.findall(r"\(\s*([^,()]+),\s*([^,()]+)\)", s)]
    if not pts:
        raise SketchError(f"expected points like (0,1) (2,3): {s}")
    return pts


def _yes(spec, key, default=False):
    if key not in spec:
        return default
    return spec[key][-1].lower() in ("yes", "true", "on", "1")


def split_label(s):
    """`value | name` -> (value, name or None)"""
    a, sep, b = s.partition("|")
    return a.strip(), (b.strip() or None) if sep else None


def split_row(s):
    """Cells of a | table | row |; a | inside $...$ or written \\| does not split."""
    s = s.strip()
    s = s[1:] if s.startswith("|") else s
    cells, cur, maths, i = [], "", False, 0
    while i < len(s):
        c = s[i]
        if c == "\\" and s[i + 1:i + 2] == "|":
            cur, i = cur + "|", i + 2
            continue
        if c == "\\" and s[i + 1:i + 2] == "$":
            cur, i = cur + "\\$", i + 2
            continue
        if c == "$":
            maths = not maths
        if c == "|" and not maths:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    if cur.strip():
        cells.append(cur.strip())
    return cells


def is_rule_row(cells):
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells)


def nice_step(span, target=5):
    raw = span / target
    p = 10 ** math.floor(math.log10(raw))
    return next(m * p for m in (1, 2, 5, 10) if m * p >= raw * 0.999)


# ------------------------------------------------------------------ drawing

class SketchMixin:
    """Needs the Renderer: rng, page, ink, xh, line_h, base, measure, write_chars, parse_inline."""

    def free(self, pts, w=0.13, amp=2.6, ink=None, ruled=False):
        """One pen stroke along pts (page coordinates); ruled = along a ruler or compass."""
        R, xh, u = self.rng, self.xh, self.unit
        w, amp = w * xh, amp * u * min(1.4, max(0.3, self.mess / 1.35))
        d = [0.0]
        for p, q in zip(pts, pts[1:]):
            d.append(d[-1] + math.dist(p, q))
        T = d[-1] or 1.0
        n = max(3, int(T / (5 * u)))
        amp = min(amp, T * 0.022 + 0.4)
        if ruled:
            amp = min(amp, 0.3 * u)
        waves = [(amp * R.uniform(0.6, 1), R.uniform(260, 420) * u, R.uniform(0, 6.3)),
                 (amp * 0.4 * R.uniform(0.6, 1), R.uniform(80, 130) * u, R.uniform(0, 6.3)),
                 (min(0.55 * u, amp * 0.2), R.uniform(22, 36) * u, R.uniform(0, 6.3))]
        ph, pl = R.uniform(0, 6.3), R.uniform(90, 170) * u
        out, k = [], 0
        for i in range(n + 1):
            t = T * i / n
            while k < len(d) - 2 and d[k + 1] < t:
                k += 1
            (ax, ay), (bx, by) = pts[k], pts[k + 1]
            seg = math.dist(pts[k], pts[k + 1]) or 1
            f = (t - d[k]) / seg
            o = sum(a * math.sin(6.283 * t / l + p) for a, l, p in waves)
            out.append((ax + (bx - ax) * f - (by - ay) / seg * o, ay + (by - ay) * f + (bx - ax) / seg * o, t))
        K, pad = 3, int(w + 5)  # supersampled, so the width can change smoothly
        x0, y0 = int(min(p[0] for p in out)) - pad, int(min(p[1] for p in out)) - pad
        W, H = int(max(p[0] for p in out)) - x0 + pad + 1, int(max(p[1] for p in out)) - y0 + pad + 1
        m = Image.new("L", (W * K, H * K), 0)
        dr = ImageDraw.Draw(m)
        for p, q in zip(out, out[1:]):
            ww = w * (1 + (0.08 if ruled else 0.16) * math.sin(6.283 * p[2] / pl + ph))
            if T > 60 * u:  # lighter where the pen lands and lifts
                ww *= min(1, 0.65 + min(p[2], T - p[2]) / (30 * u))
            c = [((z[0] - x0) * K, (z[1] - y0) * K) for z in (p, q)]
            dr.line(c, fill=255, width=max(1, round(ww * K)))
            r = ww * K / 2
            for cx, cy in c:
                dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        self.page.stamp(ink or self.ink, m.resize((W, H), Image.LANCZOS), x0, y0)

    def line(self, p, q, w=0.14, ink=None, amp=2.8, ruled=None):
        """Straight line of the diagram: ruled or freehand, as the block asks."""
        ruled = self.ruled if ruled is None else ruled
        g = lambda: self.rng.gauss(0, (0.4 if ruled else 1.2) * self.unit)
        self.free([(p[0] + g(), p[1] + g()), (q[0] + g(), q[1] + g())], w, amp, ink, ruled)

    def poly(self, pts, ink=None, w=0.14, closed=False, head=False):
        pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 0.5]
        if closed:
            pts = pts + pts[:1]
        for p, q in zip(pts, pts[1:]):
            self.line(p, q, w, ink)
        if head and len(pts) > 1:
            self.head(pts[-1], (pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]), ink)

    def head(self, tip, d, ink=None, size=0.62):
        """Open arrow head at tip, pointing along d."""
        l = math.hypot(*d) or 1
        ux, uy, a = d[0] / l, d[1] / l, self.xh * size
        g = lambda: self.rng.gauss(0, 0.06 * a)
        self.free([(tip[0] - ux * a - uy * a * 0.55 + g(), tip[1] - uy * a + ux * a * 0.55 + g()), tip,
                   (tip[0] - ux * a + uy * a * 0.55 + g(), tip[1] - uy * a - ux * a * 0.55 + g())], 0.13, 0.5, ink)

    def ring(self, cx, cy, r, ink=None, w=0.14, ruled=None):
        """Circle in one go: the pen overshoots the start a little (compass if ruled)."""
        ruled = self.ruled if ruled is None else ruled
        R = self.rng
        a0, over = R.uniform(-2.4, -1.2), 0.0 if ruled else R.uniform(0.05, 0.25)
        k1, k2, p1, p2 = (0, 0, 0, 0) if ruled else (R.uniform(0.008, 0.022), R.uniform(0.004, 0.012), R.uniform(0, 6.3), R.uniform(0, 6.3))
        n = max(24, int(r / 3))
        pts = []
        for i in range(n + 1):
            a = a0 + (2 * math.pi + over) * i / n
            q = r * (1 + k1 * math.sin(2 * a + p1) + k2 * math.sin(3 * a + p2) + (0 if ruled else 0.012 * i / n))
            pts.append((cx + q * math.cos(a), cy + q * math.sin(a)))
        self.free(pts, w, 1.0, ink, ruled)

    def dashed(self, pts, ink=None, w=0.11, dash=0.55, gap=0.42):
        """Dashes along a path."""
        d, on, left, run = self.xh, True, self.xh * dash, [pts[0]]
        for p, q in zip(pts, pts[1:]):
            p = (float(p[0]), float(p[1]))
            while True:
                l = math.dist(p, q)
                if l <= left:
                    left -= l
                    run.append(q)
                    break
                t = left / l
                p = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
                if on:
                    self.free(run + [p], w, 0.5, ink, self.ruled)
                on, left, run = not on, d * (gap if on else dash) * self.rng.uniform(0.85, 1.15), [p]
        if on and len(run) > 1:
            self.free(run, w, 0.5, ink, self.ruled)

    def hatch(self, poly, ink=None, angle=-45, gap=0.55, w=0.07):
        """Shade a polygon with parallel pen lines."""
        a = math.radians(angle + self.rng.uniform(-2, 2))
        ux, uy, nx, ny = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
        ds = [x * nx + y * ny for x, y in poly]
        step = self.xh * gap
        d = min(ds) + step * 0.6
        while d < max(ds):
            ts = []
            for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
                a0, a1 = x0 * nx + y0 * ny - d, x1 * nx + y1 * ny - d
                if (a0 < 0) != (a1 < 0):
                    f = a0 / (a0 - a1)
                    ts.append((x0 + (x1 - x0) * f) * ux + (y0 + (y1 - y0) * f) * uy)
            ts.sort()
            for t0, t1 in zip(ts[::2], ts[1::2]):
                if t1 - t0 > self.xh * 0.25:
                    m = min(self.xh * 0.12, (t1 - t0) * 0.2)
                    t0, t1 = t0 + m, t1 - m
                    self.line((ux * t0 + nx * d, uy * t0 + ny * d), (ux * t1 + nx * d, uy * t1 + ny * d), w, ink, 1.0)
            d += step * self.rng.uniform(0.85, 1.15)

    def ink_of(self, s):
        """`{red} something` -> ("red", "something"); no prefix -> (None, s)."""
        m = re.match(r"\s*\{(\w+)\}\s*(.*?)\s*(?:\{/\})?\s*$", s)
        if not m:
            return None, s.strip()
        if m.group(1) not in self.page.inks:
            raise SketchError(f"unknown colour {m.group(1)} (use: {', '.join(self.page.inks)})")
        return m.group(1), m.group(2)

    @staticmethod
    def styles(names):
        """Line style of each (ink, name): named curves in the same ink become solid, dashed, long-dashed."""
        seen, out = {}, []
        for ink, name in names:
            out.append(seen.get(ink, 0) % 3 if name else 0)
            if name:
                seen[ink] = seen.get(ink, 0) + 1
        return out

    def styled(self, pts, ink, style):
        if style:
            self.dashed(pts, ink, 0.15, *((0.55, 0.45) if style == 1 else (1.5, 0.5)))
        else:
            self.curve(pts, ink)

    def legend(self, items, y):
        """Names of the curves, right-aligned on one row. items: (ink, name, style);
        style: 0-2 as in styles(), "x" for points, "b0"-"b2" for bar fills."""
        items = [i for i in items if i[1]]
        xh, x, k = self.xh, self.right - 10 * self.unit, 0.75
        for ink, name, style in reversed(items):
            chars = self.parse_inline(name, {})
            x -= self.measure(chars, xh * k) * 1.05
            self.label(chars, x, y, k, "l", ink)
            x -= xh * 0.5
            a, m = x - xh * 2.0, y - xh * 0.4
            if style == "x":
                self.cross(x - xh, m, ink)
            elif isinstance(style, str):
                q = [(a + xh * 0.6, m + xh * 0.5), (a + xh * 0.6, m - xh * 0.6), (x, m - xh * 0.6), (x, m + xh * 0.5)]
                self.poly(q, ink, closed=True)
                for ang in (-45, 45)[:int(style[1])]:
                    self.hatch(q, ink, ang, 0.4)
            elif style:
                self.dashed([(a, m), (x, m)], ink, 0.15, *((0.5, 0.25) if style == 1 else (0.85, 0.3)))
            else:
                self.line((a, m), (x, m), 0.16, ink, 1.0)
            x -= xh * 3.0

    def label(self, s, x, y, k=0.78, align="l", ink=None):
        """Short text at x, y (baseline). A little air after a 1 keeps 13 from reading as 8."""
        xh, ink = self.xh * k, ink or self.ink
        chars = s if isinstance(s, list) else self.parse_inline(s, {})
        parts, cur = [], []
        for i, c in enumerate(chars):
            cur.append(c)
            if c[0] == "1" and i + 1 < len(chars) and chars[i + 1][0].isdigit():
                parts.append(cur)
                cur = []
        parts.append(cur)
        gap = xh * 0.16
        w = sum(self.measure(p, xh) for p in parts) + gap * (len(parts) - 1)
        x -= {"l": 0, "c": w / 2, "r": w}[align]
        for p in parts:
            placed, x = self.write_chars(p, x, y, xh, ink, 0)
            self.decorate(placed, y, xh, ink, 0, x)
            x += gap

    # ---- tables
    def table(self, rows, header):
        R, L, xh = self.rng, self.line_h, self.xh
        g = lambda sd: R.gauss(0, sd * self.unit * (0.3 if self.ruler else 1))
        n = max(len(r) for r in rows)
        rows = [[self.parse_inline(c, {}) for c in r] + [[]] * (n - len(r)) for r in rows]
        k = 0.95
        x0 = self.margin_x + xh * 0.4
        avail = self.right - x0
        need = lambda k: [max(self.measure(r[c], xh * k * 1.08) for r in rows) + xh * 1.5 for c in range(n)]
        ws = need(k)
        while sum(ws) > avail and k > 0.6:
            k -= 0.05
            ws = need(k)
        if sum(ws) > avail:
            raise SketchError("table too wide for the page: use fewer columns or shorter cells")
        # comfortable columns: share some of the free width, more evenly than the text asks for
        want = max(xh * 8 * n, sum(ws) * 1.15)
        if sum(ws) < min(avail, want):
            even = min(avail, want) / n
            if max(ws) <= even:
                ws = [even] * n
            else:
                extra = (min(avail, want) - sum(ws)) / n
                ws = [w + extra for w in ws]
        xs = [x0]
        for w in ws:
            xs.append(xs[-1] + w)
        # tall maths (fractions) gets a taller row
        box = lambda r: [self.math_box(st["math"], xh * k) for cell in r for c, st in cell if c == "\x02"]
        big = xh / L > 0.35  # squared paper: letters nearly fill a line, so rows need more air
        hs = []
        for r in rows:
            tall = max([b.a + b.d for b in box(r)] or [0]) + xh * 0.5
            hs.append(max(1.3 if big else 1, math.ceil(tall / L)))
        limit = self.bottom
        i = 0
        while i < len(rows):
            left = int((limit - self.base) / L + 1e-6) + 1
            rest = sum(hs[i:])
            per_page = int((limit - self.first_base) / L + 1e-6) + 1
            if self.base > self.first_base + 1 and rest > left and (rest <= per_page or left < 3):
                self.new_page()
                left = per_page
            j, used = i, 0
            while j < len(rows) and (used + hs[j] <= left or j == i):
                used += hs[j]
                j += 1
            top = self.base - L * (0.8 if self.rest else 0.4 if big else 0.55)
            ys = [top]
            for h in hs[i:j]:
                ys.append(ys[-1] + h * L)
            u = self.unit
            for y in ys:
                self.free([(xs[0] + R.uniform(-9, 3) * u, y + g(2.5)), (xs[-1] + R.uniform(-4, 12) * u, y + g(3.5))], amp=3, ruled=self.ruler)
            for x in xs:
                self.free([(x + g(2.5), ys[0] + R.uniform(-8, 3) * u), (x + g(3.5), ys[-1] + R.uniform(-3, 10) * u)], amp=3, ruled=self.ruler)
            for q, r in enumerate(rows[i:j]):
                bx = box(r)
                shift = (max(b.a for b in bx) - max(b.d for b in bx)) / 2 if bx and hs[i + q] >= 2 else xh * 0.55
                yb = (ys[q] + ys[q + 1]) / 2 + shift
                if self.rest:  # on the ruled line; tall maths moves down to a lower one
                    yb = ys[q] + L * (0.8 + max(0, math.ceil((max([b.a for b in bx] or [0]) - L * 0.75) / L)))
                head = header and i + q == 0
                for c, cell in enumerate(r):
                    if cell:
                        self.label(cell, (xs[c] + xs[c + 1]) / 2, yb, k * (0.9 if head else 1), "c")
            self.base += (math.ceil(used - 1e-6) - 1) * L
            i = j
            if i < len(rows):
                self.new_page()
        if big:  # keep the next line off the border
            self.next_line()

    # ---- axes shared by plots and Bode plots
    def axes(self, ty, by, xr, yr, xt, yt, xlab, ylab, logx=False, grid=False, cross=False,
             xs=None, names=None, below=False, yright=False):
        """Draw axes; returns X, Y mapping values to page coordinates.
        xs: fixed left and right ends; names: texts for the x ticks; below: x label under the numbers."""
        R, xh, u = self.rng, self.xh, self.unit
        rul = self.axes_ruled
        g = lambda sd: R.gauss(0, sd * u * (0.35 if rul else 1))
        ytxt = [f"{v:g}" for v in yt]
        x0 = self.margin_x + max(self.measure(self.parse_inline(t, {}), xh * 0.8) for t in ytxt or ["0"]) + xh * 2.4
        x1 = self.right - 35 * u
        if xs:
            x0, x1 = xs
        if logx:
            lo, hi = math.log10(xr[0]), math.log10(xr[1])
            X = lambda v: x0 + (math.log10(v) - lo) / (hi - lo) * (x1 - x0)
        else:
            X = lambda v: x0 + (v - xr[0]) / (xr[1] - xr[0]) * (x1 - x0)
        Y = lambda v: by - (v - yr[0]) / (yr[1] - yr[0]) * (by - ty)
        ax = X(0) if cross and not logx and xr[0] < 0 < xr[1] else x0
        ay = Y(0) if cross and yr[0] < 0 < yr[1] else by
        if grid:  # only when asked for
            for v in yt:
                self.free([(x0, Y(v)), (x1, Y(v))], 0.03, 1.2, None, rul)
            for v in xt:
                self.free([(X(v), by), (X(v), ty)], 0.03, 1.2, None, rul)
        self.free([(ax + g(2), by + R.uniform(6, 16) * u), (ax + g(3), ty - 28 * u)], amp=3, ruled=rul)
        self.free([(x0 - R.uniform(5, 16) * u, ay + g(2)), (x1 + 25 * u, ay + g(3))], amp=3.2, ruled=rul)
        a, b = R.uniform(9, 13) * u, R.uniform(12, 18) * u
        tip = ty - 30 * u
        self.free([(ax - a, tip + b), (ax + g(1.5), tip - u), (ax + a + g(2), tip + b + g(3))], 0.12, 0.6)
        tip = x1 + 27 * u
        self.free([(tip - b, ay - a), (tip + u, ay + g(1.5)), (tip - b + g(3), ay + a + g(2))], 0.12, 0.6)
        if ylab:
            self.label(ylab, ax + 22 * u, ty - 14 * u, 0.8)
        for v, t in zip(yt, ytxt):
            if ax != x0 and v == 0:
                continue
            y = Y(v) + g(1.2)
            self.free([(ax - R.uniform(6, 12) * u, y + g(1.5)), (ax + R.uniform(5, 11) * u, y + g(1.5))], amp=0.8)
            self.label(t, ax + (18 if yright else -18) * u + g(2.5), Y(v) + xh * 0.4 + g(2), 0.78, "l" if yright else "r")
        for i, v in enumerate(xt):
            if ay != by and ax != x0 and v == 0:
                self.label("0", ax - 12 * u, ay + xh * 1.5, 0.78, "r")
                continue
            x = X(v) + g(1.2)
            self.free([(x + g(1.5), ay - R.uniform(7, 12) * u), (x + g(1.5), ay + R.uniform(6, 11) * u)], amp=0.8)
            self.label(names[i] if names else f"{v:g}", X(v) + g(3), ay + xh * 1.8 + g(2), 0.78, "c")
        if logx:
            for v in xt:
                for m in range(2, 10):
                    if v * m < xr[1] * 0.999:
                        x = X(v * m) + g(0.9)
                        self.free([(x, ay + R.uniform(-1, 3) * u), (x + g(1.3), ay - R.uniform(5, 10) * u)], 0.09, 0.4)
        if xlab and below == "right" and ay == by:
            self.label(xlab, x1 + 20 * u, by + xh * 3.5, 0.75, "r")
        elif xlab and below is True:
            self.label(xlab, (x0 + x1) / 2, by + xh * 3.7, 0.8, "c")
        elif xlab:
            self.label(xlab, x1 + 20 * u, ay - xh * 0.8, 0.7, "r")
        return X, Y

    def curve(self, pts, ink=None):
        """A long curve: a few strokes with small overlaps where the pen was lifted."""
        R, N = self.rng, len(pts) - 1
        if N < 1:
            return
        cuts = [0, int(N * R.uniform(0.36, 0.44)), int(N * R.uniform(0.68, 0.76)), N] if N > 60 else [0, N]
        for a, b in zip(cuts, cuts[1:]):
            dy = R.gauss(0, 1.2 * self.unit)
            self.free([(x, y + dy) for x, y in pts[max(0, a - 5):min(N, b + 3) + 1]], 0.16, 2.6, ink)

    def segments(self, pts, ink=None):
        """Straight pieces, one stroke each, not quite meeting at the corners."""
        R, u = self.rng, self.unit
        for i, (p, q) in enumerate(zip(pts, pts[1:])):
            l = math.dist(p, q) or 1
            ux, uy = (q[0] - p[0]) / l, (q[1] - p[1]) / l
            loose = 0.25 if self.ruled else 1
            a = 0 if i == 0 else R.uniform(0, 5) * u * loose
            b = 0 if i == len(pts) - 2 else R.uniform(1, 7) * u * loose
            g = lambda: R.gauss(0, u * loose)
            self.free([(p[0] - ux * a + g(), p[1] - uy * a + g()), (q[0] + ux * b + g(), q[1] + uy * b + g())], 0.16, 2.8, ink, self.ruled)

    def cross(self, x, y, ink=None):
        e = lambda: (6 + self.rng.uniform(-1, 3)) * self.unit
        self.free([(x - e(), y - e()), (x + e(), y + e())], 0.12, 0.6, ink)
        self.free([(x - e(), y + e()), (x + e(), y - e())], 0.12, 0.6, ink)

    def frames(self, heights, extra=2.0):
        """Reserve stacked plots (heights in lines); yields (top, bottom) in pixels.
        extra: lines for the label above and the numbers below.
        Squeezes a little to keep them on the current page, else moves to the next one."""
        L = self.line_h
        limit = self.bottom
        room = lambda: (limit - self.base) / L + 1
        total = lambda hs: sum(hs) + extra * len(hs)
        k = (room() - extra * len(heights)) / sum(heights)
        full = (limit - self.first_base) / L + 1
        if k < 0.72 and self.base > self.first_base + 1 and total(heights) <= full:
            self.new_page()
            k = (room() - extra * len(heights)) / sum(heights)
        if k >= 0.72:
            heights = [h * min(1, k) for h in heights]
        start, used = self.base, 0.0  # only whole lines count once the last plot is done
        for h in heights:
            if h + extra > room() + 1e-6:
                if self.base > self.first_base + 1:
                    self.new_page()
                    start, used = self.base, 0.0
                h = min(h, room() - extra)
            top = self.base + L * 0.35
            yield top, top + h * L
            used += h + extra
            self.base = start + used * L
        self.base = start + (math.ceil(used - 1e-6) - 1) * L

    def room(self, h):
        """Reserve h lines for a free-standing diagram; returns its top in pixels."""
        L, n = self.line_h, math.ceil(h - 1e-6)
        if n > (self.bottom - self.first_base) / L + 1 + 1e-6:
            raise SketchError("diagram is taller than the page: make it smaller or split it")
        if self.base + (n - 1) * L > self.bottom + 1:
            self.new_page()
        top = self.base - L * 0.6
        self.base += (n - 1) * L
        return top

    def window(self, xr, yr, h):
        """Same scale on both axes: widen a range to fill the frame. Returns xr, yr, (x0, x1)."""
        a, b = self.margin_x + self.xh * 1.5, self.right - 35 * self.unit
        s = max((xr[1] - xr[0]) / (b - a), (yr[1] - yr[0]) / h)
        w = min(b - a, (xr[1] - xr[0]) / s * 1.2)
        cx, cy = (xr[0] + xr[1]) / 2, (yr[0] + yr[1]) / 2
        mid = (a + b) / 2
        return (cx - s * w / 2, cx + s * w / 2), (cy - s * h / 2, cy + s * h / 2), (mid - w / 2, mid + w / 2)

    @staticmethod
    def runs(pts, xr, yr, X, Y, gap=3.0):
        """Split a path where it leaves the frame; map to pixels and drop crowded points."""
        px, py = (xr[1] - xr[0]) * 0.01, (yr[1] - yr[0]) * 0.01
        out, run = [], []
        for x, y in pts:
            if math.isfinite(x) and math.isfinite(y) and xr[0] - px <= x <= xr[1] + px and yr[0] - py <= y <= yr[1] + py:
                p = (X(x), Y(y))
                if not run or math.dist(p, run[-1]) >= gap:
                    run.append(p)
            elif run:
                out.append(run)
                run = []
        return [r for r in out + [run] if len(r) > 1]

    # ---- plots
    def dia_plot(self, spec):
        _check(spec, ("x", "y", "xlabel", "ylabel", "xstep", "ystep", "xscale", "height", "curve",
                      "line", "points", "mark", "circle", "aspect", "note"))
        names = []

        def read(key, fn):
            out = []
            for v in spec.get(key, []):
                ink, v = self.ink_of(v)
                v, name = split_label(v) if key != "mark" else (v, None)
                names.append((ink, name, key not in ("points", "mark")))
                out.append((ink, fn(v)))
            return out

        def circle(v):
            m = re.fullmatch(r"(\(.*?\))\s*(\S+)", v)
            if not m or _num(m.group(2)) <= 0:
                raise SketchError(f"circle needs a centre and a radius, like (0,0) 2: {v}")
            return _points(m.group(1))[0] + (_num(m.group(2)),)
        fns, polys, dots = read("curve", parse_fn), read("line", _points), read("points", _points)
        marks = read("mark", lambda v: (_points(v)[0], v[v.index(")") + 1:].strip()))
        rings = read("circle", circle)
        st = self.styles([n[:2] if n[2] else (None, None) for n in names])
        names = [(i, n, s if line else "x") for (i, n, line), s in zip(names, st)]
        fst, pst, rst = st[:len(fns)], st[len(fns):], st[len(st) - len(rings):]
        known = [p for _, q in polys + dots for p in q] + [m[0] for _, m in marks]
        ext = known + [(x + sx * r, y + sy * r) for _, (x, y, r) in rings for sx, sy in ((1, 1), (-1, -1))]
        if not fns and not ext:
            raise SketchError("plot needs a curve, line, points or circle")
        logx = spec.get("xscale", ["linear"])[-1].lower() == "log"
        equal = bool(rings) or spec.get("aspect", [""])[-1].lower() == "equal"
        if equal and logx:
            raise SketchError("a circle needs a normal (not log) x axis")
        if "x" in spec:
            xr = _range(spec["x"][-1])
        elif ext and len({p[0] for p in ext}) > 1:
            xr = (min(p[0] for p in ext), max(p[0] for p in ext))
            if equal:
                xr = (min(0, xr[0]) - 0.15 * (xr[1] - xr[0]), max(0, xr[1]) + 0.15 * (xr[1] - xr[0]))
        else:
            xr = (0.1, 100) if logx else (0, 10)
        if logx and xr[0] <= 0:
            raise SketchError("a log x axis must start above 0")
        if logx:
            xr = (10 ** math.floor(math.log10(xr[0]) + 1e-9), 10 ** math.ceil(math.log10(xr[1]) - 1e-9))
        xv = np.geomspace(*xr, 600) if logx else np.linspace(*xr, 600)
        ys = [(ink, f(xv)) for ink, f in fns]
        if "y" in spec:
            yr = _range(spec["y"][-1])
        else:
            vals = np.concatenate([v[np.isfinite(v)] for _, v in ys] + [np.array([p[1] for p in ext])])
            if not len(vals):
                raise SketchError("the curve has no values on this x range")
            lo, hi = min(0, float(vals.min())), max(0, float(vals.max()))
            st = nice_step((hi - lo) or 1)
            yr = (math.floor(lo / st + 1e-9) * st, math.ceil(hi / st - 1e-9) * st or (st if lo == 0 else 0))
        h = min(16, max(3, _num(spec.get("height", ["8" if equal else "6"])[-1])))
        for ty, by in self.frames([h], 2.0 if yr[0] < 0 < yr[1] or equal else 2.7):
            xs = None
            if equal:
                xr, yr, xs = self.window(xr, yr, by - ty)
                st = str(nice_step((xr[1] - xr[0]) / (xs[1] - xs[0]) * 64 * self.unit, 1))
                spec.setdefault("xstep", [st])
                spec.setdefault("ystep", [st])
            xt = [10.0 ** i for i in range(round(math.log10(xr[0])), round(math.log10(xr[1])) + 1)] if logx \
                else self.ticks(xr, spec, "xstep")
            yt = self.ticks(yr, spec, "ystep")
            X, Y = self.axes(ty, by, xr, yr, xt, yt, spec.get("xlabel", ["x"])[-1],
                             spec.get("ylabel", ["y"])[-1], logx, _yes(spec, "grid"), cross=True, xs=xs, below="right")
            for (ink, v), sty in zip(ys, fst):
                for run in self.runs(zip(xv, v), xr, yr, X, Y, 0):
                    self.styled(run, ink, sty)
            for (ink, (x, y, r)), sty in zip(rings, rst):
                if sty:
                    self.styled([(X(x + r * math.cos(a)), Y(y + r * math.sin(a))) for a in np.linspace(0, 2 * math.pi, 150)], ink, sty)
                else:
                    self.ring(X(x), Y(y), X(x + r) - X(x), ink, 0.16)
            inside = lambda p: xr[0] <= p[0] <= xr[1] and yr[0] <= p[1] <= yr[1]
            if not all(inside(p) for p in known):
                raise SketchError("a point lies outside the x or y range")
            for (ink, q), sty in zip(polys, pst):
                q = [(X(a), Y(b)) for a, b in q]
                self.styled(q, ink, sty) if sty else self.segments(q, ink)
            for ink, q in dots:
                for a, b in q:
                    self.cross(X(a), Y(b), ink)
            for ink, ((a, b), t) in marks:
                self.cross(X(a), Y(b), ink)
                if t:
                    # under the point where a curve climbs away from it, above it otherwise
                    ahead = min(xr[1], a * 1.1 if logx else a + (xr[1] - xr[0]) * 0.05)
                    near = [f(np.array([a, ahead])) for _, f in fns]
                    up = any(abs(v[0] - b) <= (yr[1] - yr[0]) * 0.03 and v[1] > v[0] for v in near)
                    self.label(t, X(a) + 12 * self.unit, Y(b) + self.xh * (1.3 if up else -0.8), 0.7, "l", ink)
            self.notes(spec, X, Y, xr, yr)
            self.legend(names, ty - 14 * self.unit)

    def notes(self, spec, X, Y, xr, yr):
        """note: (x,y) text - words written at a point of a graph."""
        for v in spec.get("note", []):
            ink, v = self.ink_of(v)
            if ")" not in v:
                raise SketchError(f"note needs a point and a text, like (2,5) text: {v}")
            (a, b), t = _points(v[:v.index(")") + 1])[0], v[v.index(")") + 1:].strip()
            if not (xr[0] <= a <= xr[1] and yr[0] <= b <= yr[1]):
                raise SketchError(f"this note lies outside the graph: {v}")
            self.label(t, X(a), Y(b), 0.65, "l", ink)

    @staticmethod
    def ticks(r, spec, key, target=5):
        st = _num(spec[key][-1]) if key in spec else nice_step(r[1] - r[0], target)
        if st <= 0 or (r[1] - r[0]) / st > 40:
            raise SketchError(f"{key} gives too many ticks")
        a = math.ceil(r[0] / st - 1e-9)
        return [round(i * st, 10) + 0.0 for i in range(a, math.floor(r[1] / st + 1e-9) + 1)]

    def dia_bode(self, spec):
        _check(spec, ("tf", "w", "height", "grid", "show", "corners", "slopes", "note", "parts"))
        if "tf" not in spec:
            raise SketchError("bode needs tf: for example tf: 100/((s+2)(s+10))")
        ink, tf = self.ink_of(spec["tf"][-1])
        g = parse_tf(tf)
        zs, ps = list(np.roots(g.n)), list(np.roots(g.d))
        for z in list(zs):  # cancel common factors
            q = next((p for p in ps if abs(p - z) <= 1e-6 * max(1, abs(z))), None)
            if q is not None:
                zs.remove(z)
                ps.remove(q)
        tiny = 1e-9
        n0 = sum(abs(z) < tiny for z in zs) - sum(abs(p) < tiny for p in ps)  # zeros minus poles at the origin
        z1, p1 = [z for z in zs if abs(z) >= tiny], [p for p in ps if abs(p) >= tiny]
        lead = np.trim_zeros(g.n, "f")[0] / np.trim_zeros(g.d, "f")[0]
        K = abs(lead) * np.prod([abs(z) for z in z1]) / np.prod([abs(p) for p in p1])
        corners = []
        for r in sorted(abs(r) for r in z1 + p1):
            if not corners or r > corners[-1] * 1.001:
                corners.append(float(r))
        if "w" in spec:
            a, b = _range(spec["w"][-1])
            if a <= 0:
                raise SketchError("w must start above 0")
            lo, hi = math.floor(math.log10(a) + 1e-9), math.ceil(math.log10(b) - 1e-9)
        else:
            c = corners or [1.0]
            lo, hi = math.floor(math.log10(c[0]) + 1e-9) - 1, math.ceil(math.log10(c[-1]) - 1e-9) + 2
        corners = [c for c in corners if 10 ** lo < c < 10 ** hi]
        w = np.geomspace(10.0 ** lo, 10.0 ** hi, 1201)

        def asym(v):
            out = 20 * math.log10(K) + 20 * n0 * np.log10(v)
            for r in z1:
                out = out + np.maximum(0, 20 * np.log10(v / abs(r)))
            for r in p1:
                out = out - np.maximum(0, 20 * np.log10(v / abs(r)))
            return out
        jw = 1j * w
        mag = 20 * math.log10(abs(lead)) + sum(20 * np.log10(np.maximum(abs(jw - z), 1e-12)) for z in zs) \
            - sum(20 * np.log10(np.maximum(abs(jw - p), 1e-12)) for p in ps)
        ang = lambda r: np.unwrap(np.angle(jw - r))
        # a complex pair contributes 0 (left half plane) or +-360 at w = 0; a real one 0 or 180
        phase = np.zeros_like(w) + (-math.pi if lead < 0 else 0) + sum(ang(z) for z in zs) - sum(ang(p) for p in ps)
        phase = np.degrees(phase)
        parts = []  # phase of each pole and zero on its own, when asked for
        if _yes(spec, "parts"):
            for rs, sg, nm in ((zs, 1, "zero"), (ps, -1, "pole")):
                for r in rs:
                    if abs(r) < tiny:
                        parts.append((nm + " at 0", np.full_like(w, 90.0 * sg), 10.0 ** lo))
                    elif abs(r.imag) < 1e-9 and r.real < 0:  # straight-line rule: a tenth to ten times the corner
                        parts.append((f"{nm} {abs(r):.3g}", sg * 45 * np.clip(np.log10(w / abs(r)) + 1, 0, 2), abs(r)))
                    elif r.imag >= 0:
                        v = ang(r) + (ang(np.conj(r)) if r.imag > 1e-9 else 0)
                        v = v - 2 * math.pi * round(float(v[0]) / (2 * math.pi))
                        parts.append((f"{nm}{'s' if r.imag > 1e-9 else ''} {abs(r):.3g}", sg * np.degrees(v), abs(r)))
        show = spec.get("show", ["asymptote"])[-1].lower()
        if show not in ("asymptote", "actual", "both"):
            raise SketchError("show is asymptote, actual or both")
        knots = np.array([10.0 ** lo] + corners + [10.0 ** hi])
        used = np.concatenate(([asym(knots)] if show != "actual" else []) + ([mag] if show != "asymptote" else []))
        step = 20 if np.ptp(used) <= 130 else 40
        while np.ptp(used) / step > 7:
            step *= 2
        m0, m1 = step * math.floor(used.min() / step + 1e-3), step * math.ceil(used.max() / step - 1e-3)
        if np.ptp(used) < 1:  # flat: keep the line off the axis
            m0, m1 = m0 - step, m1 + step
        m1 = max(m1, m0 + step)
        m1 = max(m1, 0) if m1 >= -step else m1
        ps_ = 45 if np.ptp(phase) <= 280 else 90
        every = np.concatenate([phase] + [v for _, v, _ in parts])
        f0, f1 = ps_ * math.floor(every.min() / ps_ + 0.02), ps_ * math.ceil(every.max() / ps_ - 0.02)
        if f1 - f0 < 2 * ps_:  # flat phase: leave air around the line
            f0, f1 = f0 - ps_, f1 + ps_
        if -ps_ <= f1 < 0:
            f1 = 0
        xt = [10.0 ** i for i in range(lo, hi + 1)]
        H = min(14, max(3, _num(spec.get("height", ["6.4"])[-1])))
        grid, xh = _yes(spec, "grid"), self.xh
        fr = self.frames([H, H * 0.86])
        ty, by = next(fr)
        wl = r"$\omega$ (rad/s)"
        xr = (10.0 ** lo, 10.0 ** hi)
        X, Y = self.axes(ty, by, xr, (m0, m1), xt, list(range(m0, m1 + 1, step)), "", "Magnitude (dB)", True, grid)
        if show != "actual":
            self.segments([(X(a), Y(b)) for a, b in zip(knots, asym(knots))], ink)
        if show != "asymptote":
            self.styled([(X(a), Y(b)) for a, b in zip(w[::4], mag[::4])], ink, 1 if show == "both" else 0)
        if spec.get("corners", ["yes"])[-1].lower() != "no":
            last = -1e9
            for c in corners:
                y = Y(float(asym(np.array([c]))[0] if show != "actual" else np.interp(c, w, mag)))
                self.cross(X(c), y)
                t = rf"$\omega$={c:.3g}"
                tw = self.measure(self.parse_inline(t, {}), xh * 0.7)
                i = corners.index(c)
                near = i + 1 < len(corners) and X(corners[i + 1]) - X(c) < tw + 14 * self.unit
                if near and X(c) - tw - 8 > last and X(c) - tw > X(xr[0]):  # label on the left, clear of the next one
                    self.label(t, X(c) - 8 * self.unit, y - xh * 0.8, 0.7, "r")
                    last = X(c)
                else:
                    up = 2.2 if X(c) < last else 0.8  # crowded: one step higher
                    self.label(t, X(c) + 8 * self.unit, y - xh * up, 0.7)
                    last = X(c) + 8 + tw
        if _yes(spec, "slopes"):  # under each piece, clear of the corner labels above
            for a, b in zip(knots, knots[1:]):
                va, vb = asym(np.array([a, b]))
                sl = round(float((vb - va) / math.log10(b / a)))
                mid = math.sqrt(a * b)
                x, y = X(mid), Y(float(asym(np.array([mid]))[0]))
                t = f"{sl:+d} dB/dec" if sl else "0 dB/dec"
                if self.measure(self.parse_inline(t, {}), xh * 0.65) > (X(b) - X(a)) * 1.6:
                    t = f"{sl:+d}" if sl else "0"
                self.label(t, x + (0 if not sl else -8 if sl < 0 else 8) * self.unit, y + xh * 1.5, 0.65, "c" if not sl else "r" if sl < 0 else "l")
        self.notes(spec, X, Y, xr, (m0, m1))
        ty, by = next(fr)
        X, Y = self.axes(ty, by, xr, (f0, f1), xt, list(range(f0, f1 + 1, ps_)), wl, "Phase (deg)", True, grid)
        self.curve([(X(a), Y(b)) for a, b in zip(w[::5], phase[::5])], ink)
        for t, v, c in parts:
            self.styled([(X(a), Y(b)) for a, b in zip(w[::5], v[::5])], ink, 1)
            at = xr[1] / 20 if t.endswith("at 0") else min(max(c * 1.6, xr[0] * 1.3), xr[1] / 4)
            self.label(t, X(at) + 6 * self.unit, Y(float(np.interp(at, w, v))) - xh * 0.5, 0.65)
        for _ in fr:
            pass
