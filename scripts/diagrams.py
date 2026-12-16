"""Hand-drawn charts, control plots, block diagrams, circuits and flowcharts.

Each `dia_<kind>` method draws one fenced block. The strokes, axes, plot and
bode come from sketch.py; the block syntax is described in SKILL.md.
"""
import math
import re

import numpy as np

from sketch import (Rational, SketchError, SketchMixin, _check, _num, _points, _range, _yes, nice_step, parse_fn,
                    parse_tf, split_label)

KINDS = ("plot", "bode", "nyquist", "rootlocus", "polar", "bar", "histogram", "pie", "block", "circuit", "flow")

KEEP = {"table": 8, "plot": 10, "bode": 10, "nyquist": 11, "rootlocus": 11, "polar": 13, "bar": 10, "histogram": 10,
        "pie": 9, "block": 7, "circuit": 8, "flow": 14}  # lines a heading needs below it to stay with its diagram


def split_commas(s):
    return [p.strip() for p in re.split(r",(?![^$]*\$(?:[^$]*\$[^$]*\$)*[^$]*$)", s) if p.strip()]


def split_arrows(s):
    """Split on -> outside [...] and $...$."""
    out, cur, depth, maths, i = [], "", 0, False, 0
    while i < len(s):
        c = s[i]
        if c == "$":
            maths = not maths
        elif not maths and c in "[<":
            depth += 1
        elif not maths and (c == "]" or (c == ">" and s[i - 1:i] != "-")):
            depth = max(0, depth - 1)
        if s.startswith("->", i) and not maths and not depth:
            out.append(cur.strip())
            cur, i = "", i + 2
            continue
        cur += c
        i += 1
    return out + [cur.strip()]


class DiagramMixin(SketchMixin):

    def diagram(self, kind, spec):
        self.ruled = _yes(spec, "ruler", self.ruler)
        self.axes_ruled = spec.get("axes", ["ruler"])[-1].lower() != "freehand"
        getattr(self, "dia_" + kind)(spec)
        self.ruled = self.ruler

    # ---------------------------------------------------------------- text in shapes
    def wrap(self, text, maxw, k):
        """Lines of chars no wider than maxw (pixels); `\\\\` forces a new line."""
        lines = []
        for part in re.split(r"\s*\\\\\s+", text):
            words, cur = [[]], []
            for c in self.parse_inline(part, {}):
                if c[0] == " ":
                    words.append([])
                else:
                    words[-1].append(c)
            for w in [w for w in words if w]:
                t = cur + ([(" ", {})] if cur else []) + w
                if cur and self.measure(t, self.xh * k) > maxw:
                    lines.append(cur)
                    cur = w
                else:
                    cur = t
            lines.append(cur)
        return [l for l in lines if l] or [[]]

    def extent(self, chars, k):
        """(above, below) the baseline."""
        boxes = [self.math_box(st["math"], self.xh * k) for c, st in chars if c == "\x02"]
        xh = self.xh * k
        return max([b.a for b in boxes] + [xh * 1.35]), max([b.d for b in boxes] + [0])

    def text_size(self, lines, k):
        lead = self.xh * k * 0.95
        w = max(self.measure(l, self.xh * k) for l in lines) * 1.04
        return w, sum(sum(self.extent(l, k)) for l in lines) + lead * (len(lines) - 1)

    def text_at(self, lines, cx, cy, k, ink=None):
        lead = self.xh * k * 0.95
        y = cy - self.text_size(lines, k)[1] / 2
        for l in lines:
            a, d = self.extent(l, k)
            self.label(l, cx, y + a, k, "c", ink)
            y += a + d + lead

    # ---------------------------------------------------------------- bar, histogram, pie
    def _bars(self, spec, xr, ymax, xt, names, rects, xlab, ylab, legend, h, below):
        """rects: (x0, x1, height, ink, hatch style)."""
        st = _num(spec["ystep"][-1]) if "ystep" in spec else nice_step(ymax)
        top = math.ceil(ymax / st - 1e-9) * st
        yt = self.ticks((0, top), {"ystep": [str(st)]}, "ystep")
        for ty, by in self.frames([h], 3.2 if below else 2.2):
            X, Y = self.axes(ty, by, xr, (0, top), xt, yt, xlab, ylab, names=names, below=below)
            if _yes(spec, "grid"):
                for v in yt[1:]:
                    self.free([(X(xr[0]), Y(v)), (X(xr[1]), Y(v))], 0.03, 1.2, None, self.axes_ruled)
            sides = {round(b, 6): v for _, b, v, _, _ in rects}  # height already drawn at a shared side
            for a, b, v, ink, style in sorted(rects):
                if v <= 0:
                    continue
                before = sides.get(round(a, 6), 0)
                q = [(X(a), by), (X(a), Y(v)), (X(b), Y(v)), (X(b), by)]
                self.poly(([(X(a), Y(before))] if v > before else []) + q[1:], ink)
                if style:
                    self.hatch(q, ink, -45)
                if style == 2:
                    self.hatch(q, ink, 45)
            if _yes(spec, "values"):
                for a, b, v, ink, _ in rects:
                    self.label(f"{v:g}", (X(a) + X(b)) / 2, Y(v) - self.xh * 0.5, 0.75, "c", ink)
            self.legend(legend, ty - 14 * self.unit)

    def dia_bar(self, spec):
        _check(spec, ("bars", "xlabel", "ylabel", "ystep", "height", "values", "fill"))
        series, names = [], None
        for v in spec.get("bars", []):
            ink, v = self.ink_of(v)
            v, name = split_label(v)
            items = []
            for it in split_commas(v):
                bi, it = self.ink_of(it)
                m = re.fullmatch(r"(.*\S)\s+(-?[\d.]+)", it)
                if not m:
                    raise SketchError(f"a bar needs a name and a value, like Mon 12: {it}")
                if _num(m.group(2)) < 0:
                    raise SketchError("bars cannot be negative")
                items.append((m.group(1), _num(m.group(2)), bi or ink))
            if names is not None and [i[0] for i in items] != names:
                raise SketchError("every bars line must have the same names in the same order")
            names = [i[0] for i in items]
            series.append((items, ink, name))
        if not names:
            raise SketchError("bar needs bars: for example bars: Mon 12, Tue 15")
        fill = spec.get("fill", ["auto"])[-1].lower()
        if fill not in ("auto", "hatch", "none"):
            raise SketchError("fill is hatch or none")
        n, rects = len(series), []
        for s, (items, _, _) in enumerate(series):
            for i, (_, v, ink) in enumerate(items):
                w = 0.64 / n
                a = i + 0.18 + s * w
                rects.append((a, a + w, v, ink, {"none": 0, "hatch": 1}.get(fill, s % 3)))
        ymax = max(r[2] for r in rects)
        if ymax <= 0:
            raise SketchError("all bars are zero")
        slot = (self.right - self.margin_x - self.xh * 6) / len(names)
        if max(self.measure(self.parse_inline(t, {}), self.xh * 0.78) for t in names) > slot:
            raise SketchError("bar names are too long to fit side by side: shorten them")
        xlab = spec.get("xlabel", [""])[-1]
        self._bars(spec, (0, len(names)), ymax, [i + 0.5 for i in range(len(names))], names, rects, xlab,
                   spec.get("ylabel", [""])[-1], [(ink, t, f"b{ {'none': 0, 'hatch': 1}.get(fill, s % 3)}") for s, (_, ink, t) in enumerate(series)], self._height(spec, 6), bool(xlab))

    def _height(self, spec, default):
        return min(18, max(3, _num(spec.get("height", [str(default)])[-1])))

    def dia_histogram(self, spec):
        _check(spec, ("data", "classes", "bins", "width", "start", "xlabel", "ylabel", "ystep", "height", "values",
                      "fill", "color"))
        ink = spec["color"][-1].strip("{}") if "color" in spec else None
        if ink:
            self.ink_of("{%s} x" % ink)
        if "classes" in spec:
            edges, freq = [], []
            for it in split_commas(spec["classes"][-1]):
                m = re.fullmatch(r"(-?[\d.]+)\s*(?:-|to|\.\.)\s*(-?[\d.]+)\s+([\d.]+)", it)
                if not m:
                    raise SketchError(f"a class looks like 0-10 4: {it}")
                a, b, f = (_num(x) for x in m.groups())
                if b <= a or (edges and abs(edges[-1] - a) > 1e-9):
                    raise SketchError("classes must follow each other without gaps")
                edges += [a, b] if not edges else [b]
                freq.append(f)
        elif "data" in spec:
            data = [_num(x) for x in re.split(r"[\s,]+", " ".join(spec["data"]).strip())]
            lo, hi = min(data), max(data)
            if lo == hi:
                raise SketchError("all the data values are the same")
            w = _num(spec["width"][-1]) if "width" in spec else \
                nice_step(hi - lo, _num(spec["bins"][-1]) if "bins" in spec else math.ceil(math.log2(len(data)) + 1))
            if w <= 0 or (hi - lo) / w > 40:
                raise SketchError("too many classes: use a larger width")
            a = _num(spec["start"][-1]) if "start" in spec else math.floor(lo / w + 1e-9) * w
            if a > lo:
                raise SketchError("start is above the smallest value")
            edges = [a]
            while edges[-1] <= hi + 1e-9:  # a value on an edge belongs to the class on its right
                edges.append(round(edges[-1] + w, 10))
            freq = [sum(p - 1e-9 <= d < q - 1e-9 for d in data) for p, q in zip(edges, edges[1:])]
        else:
            raise SketchError("histogram needs data or classes")
        ws = [b - a for a, b in zip(edges, edges[1:])]
        dens = max(ws) - min(ws) > 1e-6 * max(ws)  # unequal classes: the area must show the frequency
        hs = [f / w for f, w in zip(freq, ws)] if dens else freq
        if max(hs) <= 0:
            raise SketchError("all the frequencies are zero")
        pad = (edges[-1] - edges[0]) * 0.06
        style = 1 if spec.get("fill", ["none"])[-1].lower() == "hatch" else 0
        xlab = spec.get("xlabel", [""])[-1]
        self._bars(spec, (edges[0] - pad, edges[-1] + pad), max(hs), edges, None,
                   [(a, b, v, ink, style) for a, b, v in zip(edges, edges[1:], hs)], xlab,
                   spec.get("ylabel", ["Frequency density" if dens else "Frequency"])[-1], [],
                   self._height(spec, 6), bool(xlab))

    def dia_pie(self, spec):
        _check(spec, ("slices", "show", "height", "fill"))
        items = []
        for it in split_commas(", ".join(spec.get("slices", []))):
            ink, it = self.ink_of(it)
            m = re.fullmatch(r"(.*\S)\s+([\d.]+)%?", it)
            if not m or _num(m.group(2)) <= 0:
                raise SketchError(f"a slice needs a name and a value above 0, like Rent 40: {it}")
            items.append((m.group(1), _num(m.group(2)), ink))
        if not items:
            raise SketchError("pie needs slices: for example slices: Rent 40, Food 30, Other 30")
        show = spec.get("show", ["percent"])[-1].lower()
        if show not in ("percent", "value", "none"):
            raise SketchError("show is percent, value or none")
        h = self._height(spec, 7)
        top, L, xh = self.room(h + 1.3), self.line_h, self.xh
        r = h * L / 2
        cx, cy = (self.margin_x + self.right) / 2, top + L * 0.4 + r
        total, a = sum(i[1] for i in items), -math.pi / 2
        self.ring(cx, cy, r, None, 0.15)
        tags = []
        for name, v, ink in items:
            b = a + 2 * math.pi * v / total
            if len(items) > 1:
                self.line((cx, cy), (cx + r * math.cos(a), cy + r * math.sin(a)))
            if ink or spec.get("fill", ["none"])[-1].lower() == "hatch":
                n = max(3, int((b - a) / 0.1))
                arc = [(cx + r * 0.97 * math.cos(a + (b - a) * i / n), cy + r * 0.97 * math.sin(a + (b - a) * i / n)) for i in range(n + 1)]
                self.hatch([(cx, cy)] + arc, ink, -50 + 35 * (len(tags) % 4), 0.6)
            text = {"percent": f"{name} {100 * v / total:.3g}%", "value": f"{name} {v:g}", "none": name}[show]
            tags.append([(a + b) / 2, text, ink])
            a = b
        for side in (1, -1):  # names outside, pushed apart when slices are thin
            col = sorted((t for t in tags if (math.cos(t[0]) >= 0) == (side > 0)), key=lambda t: math.sin(t[0]))
            ys = [cy + (r + xh * 1.1) * math.sin(t[0]) + xh * 0.4 for t in col]
            for i in range(1, len(ys)):
                ys[i] = max(ys[i], ys[i - 1] + xh * 2.1)
            over = (ys[-1] - (cy + r + xh * 1.9)) if ys else 0
            if over > 0:
                for i in range(len(ys) - 1, -1, -1):
                    ys[i] = min(ys[i], cy + r + xh * 1.9 - (len(ys) - 1 - i) * xh * 2.1)
            for (m, text, ink), y in zip(col, ys):
                near = y - xh * 1.2 - cy if y - xh * 0.6 > cy else cy - y  # edge of the text closest to the circle
                dy = min(1, max(0, near) / (r + xh * 0.4))
                x = cx + side * (math.sqrt(1 - dy * dy) * (r + xh * 0.4) + xh * 1.0)
                self.label(text, x, y, 0.85, "l" if side > 0 else "r", ink)

    # ---------------------------------------------------------------- control plots
    def _tf(self, spec):
        if "tf" not in spec:
            raise SketchError("this plot needs tf: for example tf: 10/((s+1)(s+2))")
        ink, src = self.ink_of(spec["tf"][-1])
        g = parse_tf(src)
        n, d = np.trim_zeros(g.n, "f"), np.trim_zeros(g.d, "f")
        zs, ps = list(np.roots(n)), list(np.roots(d))
        for z in list(zs):  # cancel common factors
            q = next((p for p in ps if abs(p - z) <= 1e-6 * max(1, abs(z))), None)
            if q is not None:
                zs.remove(z)
                ps.remove(q)
        lead = n[0] / d[0]
        return ink, Rational(lead * np.real(np.poly(zs)), np.real(np.poly(ps))), np.array(zs, complex), np.array(ps, complex)

    def even_step(self, xr, xs):
        """Tick step for equal scales: far enough apart to read on both axes."""
        return nice_step((xr[1] - xr[0]) / (xs[1] - xs[0]) * 64 * self.unit, 1)

    def _flow_arrow(self, run, f, ink):
        if len(run) < 14:
            return
        i = min(len(run) - 2, max(1, int(len(run) * f)))
        a, b = run[max(0, i - 2)], run[min(len(run) - 1, i + 2)]
        if math.dist(a, b) > 1:
            self.head(run[i], (b[0] - a[0], b[1] - a[1]), ink)

    def dia_nyquist(self, spec):
        _check(spec, ("tf", "mirror", "x", "y", "height"))
        ink, g, zs, ps = self._tf(spec)
        if len(zs) > len(ps):
            raise SketchError("nyquist needs at least as many poles as zeros")
        mags = [abs(r) for r in np.concatenate([zs, ps]) if abs(r) > 1e-9] or [1.0]
        w = np.geomspace(min(mags) * 1e-4, max(mags) * 1e4, 40000)
        with np.errstate(all="ignore"):
            G = np.polyval(g.n, 1j * w) / np.polyval(g.d, 1j * w)
        on_axis = any(abs(p.real) < 1e-7 * max(1, abs(p)) for p in ps)
        flips = np.nonzero(np.diff(np.sign(G.imag)) != 0)[0]
        cross = [G.real[i] for i in flips if np.isfinite(G.real[i]) and abs(G.imag[i]) < 0.05 * (abs(G[i]) + 1e-12)
                 and abs(G[i]) > 1e-6]
        if on_axis:  # the curve runs off to infinity: show the part around -1
            lim = 2.2 * max([1.0] + [abs(c) for c in cross if abs(c) < 1e3])
            origin = sum(abs(p) < 1e-9 for p in ps)
            if origin == 1:
                lim = max(lim, 1.2 * min(abs(G.real[0]), 1e3))
            pts = G[np.abs(G) <= lim]
        else:
            pts = G
        x0, x1 = min(-1.0, pts.real.min()), max(0.0, pts.real.max())
        y1 = max(0.35 * (x1 - x0), np.abs(pts.imag).max())
        pad = 0.14 * (x1 - x0)
        xr, yr = (x0 - pad, x1 + pad), (-1.12 * y1, 1.12 * y1)
        xr = _range(spec["x"][-1]) if "x" in spec else xr
        yr = _range(spec["y"][-1]) if "y" in spec else yr
        for ty, by in self.frames([self._height(spec, 8)]):
            xr, yr, xs = self.window(xr, yr, by - ty)
            t = {"s": [str(self.even_step(xr, xs))]}
            X, Y = self.axes(ty, by, xr, yr, [v for v in self.ticks(xr, t, "s") if v != -1], self.ticks(yr, t, "s"), "Re", "Im",
                             grid=_yes(spec, "grid"), cross=True, xs=xs)
            for run in self.runs(zip(G.real, G.imag), xr, yr, X, Y, 4):
                self.curve(run, ink)
                self._flow_arrow(run, 0.45, ink)
            if _yes(spec, "mirror", True):  # negative frequencies
                for run in self.runs(zip(G.real[::-1], -G.imag[::-1]), xr, yr, X, Y, 4):
                    self.dashed(run, ink)
                    self._flow_arrow(run, 0.55, ink)
            for _ in range(2):  # gone over twice, so it stands out
                self.cross(X(-1), Y(0), ink)
            self.label("-1", X(-1) - 4 * self.unit, Y(0) - self.xh * 0.9, 0.8, "r", ink)

    def dia_rootlocus(self, spec):
        _check(spec, ("tf", "x", "y", "height", "asymptotes"))
        ink, g, zs, ps = self._tf(spec)
        n, m = len(ps), len(zs)
        if not n or m > n:
            raise SketchError("rootlocus needs poles, and no more zeros than poles")
        lead = g.n[0] / g.d[0]
        real = lambda r: abs(r.imag) < 1e-6 * max(1, abs(r))
        num = np.concatenate([np.zeros(n - m), g.n])
        size = max([abs(p - q) for p in ps for q in np.concatenate([ps, zs])] + [1e-9])
        size = size if size > 1e-6 else max(1.0, abs(ps[0]))
        K = np.concatenate([[0], np.geomspace(1e-6, 1e7, 7000) * size ** (n - m) / abs(lead)])
        tr = np.empty((len(K), n), complex)
        tr[0] = ps
        for i, k in enumerate(K[1:], 1):  # follow each root to the nearest next one
            r = list(np.roots(g.d + k * num))
            guess = tr[i - 1] if i < 2 else 2 * tr[i - 1] - tr[i - 2]
            for j in range(n):
                q = min(range(len(r)), key=lambda c: abs(r[c] - guess[j]))
                tr[i, j] = r.pop(q)
        # where branches cross the imaginary axis
        hits = []
        for j in range(n):
            re_, im = tr[:, j].real, tr[:, j].imag
            for i in np.nonzero((re_[1:-1] * re_[2:] < 0) & (np.abs(im[1:-1]) > 1e-6 * size))[0] + 1:
                f = re_[i] / (re_[i] - re_[i + 1])
                hits.append((abs(im[i] + f * (im[i + 1] - im[i])), K[i] + f * (K[i + 1] - K[i])))
        wc = sorted({round(h[0], 6) for h in hits})
        fin = np.concatenate([ps, zs])
        q = n - m
        x0, x1 = fin.real.min(), fin.real.max()
        ymax = max(np.abs(fin.imag).max(), 1.35 * max(wc or [0]))
        if q <= 1:  # every complex branch stays finite
            c = tr[np.abs(tr.imag) > 1e-6 * size]
            if len(c):
                x0, x1, ymax = min(x0, c.real.min()), max(x1, c.real.max()), max(ymax, np.abs(c.imag).max())
        cen = float((ps.sum() - zs.sum()).real / q) if q else 0
        if q:
            x0, x1 = min(x0, cen), max(x1, cen)
        span = max(x1 - x0, ymax, 0.2 * max(abs(x0), abs(x1))) or size
        xr = (x0 - 0.3 * span, max(x1 + 0.15 * span, 0.18 * span))
        ymax = max(ymax * 1.12, 0.55 * span)
        xr = _range(spec["x"][-1]) if "x" in spec else xr
        yr = _range(spec["y"][-1]) if "y" in spec else (-ymax, ymax)
        for ty, by in self.frames([self._height(spec, 8)]):
            xr, yr, xs = self.window(xr, yr, by - ty)
            t = {"s": [str(self.even_step(xr, xs))]}
            X, Y = self.axes(ty, by, xr, yr, self.ticks(xr, t, "s"), self.ticks(yr, t, "s"), r"$\sigma$",
                             r"$j\omega$", grid=_yes(spec, "grid"), cross=True, xs=xs, yright=True)
            if q >= 2 and _yes(spec, "asymptotes", True):
                far = 2 * (xr[1] - xr[0] + yr[1] - yr[0])
                for i in range(q):
                    a = math.pi * ((2 * i + 1) if lead > 0 else 2 * i) / q
                    if abs(math.sin(a)) < 1e-9:
                        continue
                    line = [(cen + far * f * math.cos(a), far * f * math.sin(a)) for f in np.linspace(0, 1, 800)]
                    for run in self.runs(line, xr, yr, X, Y, 1)[:1]:
                        self.dashed([run[0], run[-1]], ink, 0.07)
            # real axis: thick segments with an odd (K > 0) number of poles and zeros on the right
            stops = sorted([r.real for r in fin if real(r)])
            ends = [xr[0]] + stops + [xr[1]]
            for a, b in zip(ends, ends[1:]):
                mid = (a + b) / 2
                right = sum(s > mid for s in stops)
                a, b = max(a, xr[0]), min(b, xr[1])
                if b - a > 1e-9 * span and (right % 2 == 1) == (lead > 0):
                    self.line((X(a), Y(0)), (X(b), Y(0)), 0.24, ink, 1.6)
            for j in range(n):
                z = tr[:, j]
                off = np.abs(z.imag) > 1e-6 * size
                off[1:-1] |= off[2:] | off[:-2]  # start and end on the real axis
                path = [(p.real, p.imag) if o else (math.nan, math.nan) for p, o in zip(z, off)]
                for run in self.runs(path, xr, yr, X, Y, 4):
                    self.curve(run, ink)
                    self._flow_arrow(run, 0.4, ink)
            for r in ps:
                for _ in range(2):  # gone over twice, so it stands out
                    self.cross(X(r.real), Y(r.imag), ink)
            for r in zs:
                self.ring(X(r.real), Y(r.imag), self.xh * 0.36, ink, 0.15, False)
            for v in wc:
                if v < yr[1]:
                    self.label(rf"$\omega$={v:.3g}", X(0) + self.xh * 2.6, Y(v) + self.xh * 0.4, 0.75, "l", ink)

    def dia_polar(self, spec):
        _check(spec, ("curve", "t", "rmax", "rstep", "height"))
        t0, t1 = _range(spec["t"][-1]) if "t" in spec else (0, 2 * math.pi)
        tv = np.linspace(t0, t1, 1500)
        curves, names = [], []
        for v in spec.get("curve", []):
            ink, v = self.ink_of(v)
            v, name = split_label(v)
            curves.append((ink, parse_fn(v, "t")(tv)))
            names.append((ink, name))
        if not curves:
            raise SketchError("polar needs a curve, like curve: 1 + cos(t)")
        ok = np.concatenate([r[np.isfinite(r)] for _, r in curves])
        if not len(ok) or not np.abs(ok).max():
            raise SketchError("the polar curve has no size")
        rm = _num(spec["rmax"][-1]) if "rmax" in spec else float(np.abs(ok).max())
        st = _num(spec["rstep"][-1]) if "rstep" in spec else nice_step(rm, 4)
        rm = math.ceil(rm / st - 1e-9) * st
        h, xh, u, rul = self._height(spec, 8), self.xh, self.unit, self.axes_ruled
        row = 1 if any(n for _, n in names) else 0  # the legend gets its own row above the 90 degree label
        top, L = self.room(h + 2.4 + row), self.line_h
        R = h * L / 2
        cx, cy = (self.margin_x + self.right) / 2, top + L * (1.2 + row) + R
        s = R / rm
        rings = self.ticks((0, rm), {"r": [str(st)]}, "r")[1:]
        if _yes(spec, "grid"):
            for v in rings:
                self.ring(cx, cy, v * s, None, 0.03, rul)
            for d in range(30, 180, 30):
                if d != 90:
                    a = math.radians(d)
                    self.line((cx - R * math.cos(a), cy + R * math.sin(a)), (cx + R * math.cos(a), cy - R * math.sin(a)), 0.03, None, 1.2, rul)
        e = R + 12 * u
        self.line((cx - e, cy), (cx + e, cy), 0.12, None, 3, rul)
        self.line((cx, cy + e), (cx, cy - e), 0.12, None, 3, rul)
        for d, x, y, al in ((0, cx + e + xh * 0.6, cy + xh * 0.5, "l"), (90, cx, cy - e - xh * 0.6, "c"),
                            (180, cx - e - xh * 0.6, cy + xh * 0.5, "r"), (270, cx, cy + e + xh * 1.8, "c")):
            self.label(f"{d}\u00b0", x, y, 0.8, al)
        for v in rings:
            x = cx + v * s
            self.line((x, cy - 7 * u), (x, cy + 7 * u), 0.11, None, 0.6, rul)
            self.label(f"{v:g}", x - 4 * u, cy + xh * 1.7, 0.7, "c")
        lim = (-rm, rm)
        st = self.styles(names)
        for (ink, r), sty in zip(curves, st):
            r = np.where(np.abs(r) <= rm * 1.001, r, np.nan)
            for run in self.runs(zip(r * np.cos(tv), r * np.sin(tv)), lim, lim, lambda v: cx + v * s, lambda v: cy - v * s, 4):
                self.styled(run, ink, sty)
        self.legend([(i, n, q) for (i, n), q in zip(names, st)], top + xh * 1.2)

    # ---------------------------------------------------------------- block diagrams
    def dia_block(self, spec):
        _check(spec, ("path", "feedback", "forward", "input"))
        if len(spec.get("path", [])) != 1:
            raise SketchError("block needs one path: R -> (+) -> [G] -> * -> Y")
        xh, L, k = self.xh, self.line_h, 0.9
        rs = xh * 0.95  # summing junction radius

        def block(t):
            ink, body = self.ink_of(t[1:-1])
            lines = self.wrap(body, xh * 12, k)
            w, h = self.text_size(lines, k)
            return {"kind": "block", "lines": lines, "w": max(w + xh * 1.8, xh * 3.6), "h": max(h + xh * 1.5, L * 1.05), "ink": ink}

        nodes, labels, named, counts = [], {}, {}, {"s": 0, "t": 0}
        for t in split_arrows(spec["path"][0]):
            m = re.fullmatch(r"(?:(\w+):)?\s*(?:\(([+-]?)\)|(\*))", t)
            if m:
                sort = "t" if m.group(3) else "s"
                counts[sort] += 1
                nd = {"kind": "take" if sort == "t" else "sum", "w": 0 if sort == "t" else 2 * rs,
                      "h": 0 if sort == "t" else 2 * rs, "sign": m.group(2) or "+", "ink": None}
                for nm in (m.group(1), f"{sort}{counts[sort]}"):
                    if nm:
                        named[nm] = nd
            elif t.startswith("[") and t.endswith("]"):
                nd = block(t)
            elif t:
                ink, t = self.ink_of(t)
                chars = self.parse_inline(t, {})
                nd = {"kind": "text", "chars": chars, "w": self.measure(chars, xh * k) * 1.05, "h": xh * 2, "ink": ink}
            else:
                raise SketchError("path has an empty step")
            nodes.append(nd)
        # plain text between two parts is the name of that signal, written over the arrow
        main = []
        for i, nd in enumerate(nodes):
            if nd["kind"] == "text" and 0 < i < len(nodes) - 1:
                labels[len(main)] = nd
            else:
                main.append(nd)
        if len(main) < 2:
            raise SketchError("path needs at least two parts")
        gaps = [max(xh * 2.6, labels[i]["w"] + xh * 1.8 if i in labels else 0) for i in range(1, len(main))]
        used, avail = sum(n["w"] for n in main) + sum(gaps), self.right - self.margin_x - xh
        if used > avail:
            tight = sum(n["w"] for n in main) + sum(max(xh * 1.7, labels[i]["w"] + xh * 1.2 if i in labels else 0) for i in range(1, len(main)))
            if tight > avail:
                raise SketchError("block diagram is too wide for the page: shorten the texts or use fewer blocks")
            f = (used - avail) / max(1e-6, used - tight)
            gaps = [g - f * (g - max(xh * 1.7, labels[i + 1]["w"] + xh * 1.2 if i + 1 in labels else 0)) for i, g in enumerate(gaps)]
        else:
            gaps = [g * min(1.7, 1 + (avail - used) / sum(gaps)) for g in gaps]
        x = self.margin_x + xh * 0.3 + max(0, avail - sum(n["w"] for n in main) - sum(gaps)) / 2
        for i, nd in enumerate(main):
            nd["x"] = x + nd["w"] / 2
            x += nd["w"] + (gaps[i] if i < len(gaps) else 0)

        def branch(v, start):
            parts = split_arrows(v)
            m = re.fullmatch(r"(\w+)\s*([+-]?)", parts[-1])
            b = {"mid": []}
            if not m or m.group(1) not in named or named[m.group(1)]["kind"] != "sum":
                raise SketchError(f"this must end at a summing junction (s1, s2, ...): {v}")
            b["to"], b["sign"] = named[m.group(1)], m.group(2) or ("-" if start == "feedback" else "+")
            if start == "input":
                b["text"] = self.ink_of(parts[0])
            elif parts[0] not in named or named[parts[0]]["kind"] != "take":
                raise SketchError(f"this must start at a takeoff point (t1, t2, ...): {v}")
            else:
                b["from"] = named[parts[0]]
            for p in parts[1:-1]:
                if not (p.startswith("[") and p.endswith("]")):
                    raise SketchError(f"only [blocks] can sit on this line: {p}")
                b["mid"].append(block(p))
            b["h"] = max([m["h"] for m in b["mid"]] + [xh])
            return b
        half = max(n["h"] for n in main) / 2

        def stack(bs, sign):
            """Give each branch a height; inner loops sit closer to the main line."""
            done = []
            for b in sorted(bs, key=lambda b: abs(b["from"]["x"] - b["to"]["x"])):
                lo, hi = sorted((b["from"]["x"], b["to"]["x"]))
                if b["mid"] and sum(m["w"] for m in b["mid"]) + xh * 2.2 * (len(b["mid"]) + 1) > hi - lo:
                    raise SketchError("a feedback or forward block does not fit between its ends")
                near = [d["off"] + d["h"] / 2 for d in done if d["lo"] < hi and d["hi"] > lo]
                b["off"] = max(near + [half]) + L * 0.6 + b["h"] / 2
                b.update(lo=lo, hi=hi, side=sign)
                done.append(b)
            return done
        fb = stack([branch(v, "feedback") for v in spec.get("feedback", [])], 1)
        fw = stack([branch(v, "forward") for v in spec.get("forward", [])], -1)
        ins = [branch(v, "input") for v in spec.get("input", [])]
        for b in ins:
            b["len"] = L * 0.9 + sum(m["h"] + L * 0.7 for m in b["mid"])
        up = max([half + xh * 1.4] + [b["off"] + b["h"] / 2 for b in fw] + [rs + b["len"] + xh * 2.2 for b in ins])
        down = max([half] + [b["off"] + b["h"] / 2 for b in fb])
        cy = self.room((up + down) / L + 0.5) + up + L * 0.15

        def draw(nd, cx, y):
            if nd["kind"] == "block":
                w, h = nd["w"] / 2, nd["h"] / 2
                self.poly([(cx - w, y - h), (cx + w, y - h), (cx + w, y + h), (cx - w, y + h)], nd["ink"], closed=True)
                self.text_at(nd["lines"], cx, y, k, nd["ink"])
            elif nd["kind"] == "sum":
                self.ring(cx, y, rs)
            elif nd["kind"] == "take":
                self.dot(cx, y)
            else:
                self.label(nd["chars"], cx, y + xh * 0.45, k, "c", nd["ink"])
        for i, nd in enumerate(main):
            draw(nd, nd["x"], cy)
            if i:
                p = main[i - 1]
                a = p["x"] + p["w"] / 2 + (xh * 0.5 if p["kind"] == "text" else 0)
                b = nd["x"] - nd["w"] / 2 - (xh * 0.5 if nd["kind"] == "text" else 0)
                self.poly([(a, cy), (b, cy)], head=nd["kind"] != "take")
                if i in labels:
                    self.label(labels[i]["chars"], (a + b) / 2 - xh * 0.2, cy - xh * 0.8, k * 0.9, "c", labels[i]["ink"])
                if nd["kind"] == "sum":
                    self.label(nd["sign"], nd["x"] - rs - xh * 0.5, cy - xh * 0.55, 0.85, "c")
        for b in fb + fw:
            y, s, e = cy + b["side"] * b["off"], b["from"]["x"], b["to"]["x"]
            d = 1 if e > s else -1
            free = abs(e - s) - sum(m["w"] for m in b["mid"])
            gap, x = free / (len(b["mid"]) + 1), s
            pts = [(s, cy), (s, y)]
            for m in b["mid"]:
                x += d * gap
                self.poly(pts + [(x, y)], head=True)
                draw(m, x + d * m["w"] / 2, y)
                x += d * m["w"]
                pts = [(x, y)]
            self.poly(pts + [(e, y), (e, cy + b["side"] * rs)], head=True)
            self.label(b["sign"], e + xh * 1.05, cy + b["side"] * (rs + xh * 0.8) + xh * 0.4, 0.85, "c")
        for b in ins:
            x, y = b["to"]["x"], cy - rs - b["len"]
            self.label(b["text"][1], x, y - xh * 0.6, k, "c", b["text"][0])
            for m in b["mid"]:
                self.poly([(x, y), (x, y + L * 0.7)], head=True)
                draw(m, x, y + L * 0.7 + m["h"] / 2)
                y += L * 0.7 + m["h"]
            self.poly([(x, y), (x, cy - rs)], head=True)
            self.label(b["sign"], x + xh * 0.75, cy - rs - xh * 0.4, 0.85, "c")

    def dot(self, x, y, ink=None):
        r = self.xh * 0.13
        self.free([(x - r, y), (x + r * 0.6, y + r * 0.5), (x + r * 0.5, y - r * 0.6), (x - r, y)], 0.24, 0.3, ink)

    # ---------------------------------------------------------------- flowcharts
    SHAPES = {"(": ("end", ")"), "[": ("step", "]"), "<": ("test", ">"), "/": ("io", "/")}

    def dia_flow(self, spec):
        nodes, links = {}, []
        for key, v in spec.pairs:
            if key in ("ruler", "grid", "axes"):
                continue
            if key == "link":
                body, label = split_label(v)
                ids = [i.lower() for i in split_arrows(body)]
                if len(ids) < 2 or (label and len(ids) > 2):
                    raise SketchError(f"a link looks like a -> b or a -> b | yes: {v}")
                links += [[a, b, label] for a, b in zip(ids, ids[1:])]
                continue
            ink, v = self.ink_of(v)
            if len(v) < 3 or v[0] not in self.SHAPES or v[-1] != self.SHAPES[v[0]][1]:
                raise SketchError(f"shape must be (start/end), [step], <question> or /input/: {v}")
            nodes[key] = {"kind": self.SHAPES[v[0]][0], "text": v[1:-1].strip(), "ink": ink}
        if not nodes or not links:
            raise SketchError("flow needs some shapes and a link: a -> b")
        for a, b, _ in links:
            for i in (a, b):
                if i not in nodes:
                    raise SketchError(f"link uses {i}, which is not defined")
        out = {i: [l for l in links if l[0] == i] for i in nodes}
        back, state, post = [], {}, []

        def visit(i):
            state[i] = 1
            for l in out[i]:
                if state.get(l[1]) == 1:
                    back.append(l)
                elif l[1] not in state:
                    visit(l[1])
            state[i] = 2
            post.append(i)
        for i in nodes:
            if i not in state:
                visit(i)
        order = post[::-1]
        is_back = lambda l: any(l is b for b in back)
        rank = dict.fromkeys(nodes, 0)
        for i in order:
            for l in out[i]:
                if not is_back(l):
                    rank[l[1]] = max(rank[l[1]], rank[i] + 1)
        col, taken = {}, set()

        def place(i, c):
            while (rank[i], c) in taken:
                c += 1
            col[i] = c
            taken.add((rank[i], c))
            kids = [l[1] for l in out[i] if not is_back(l)]
            for q, b in enumerate(kids):
                if b not in col:
                    place(b, c + q)
        for i in order:
            if i not in col:
                place(i, 0)
        ncol, nrank = max(col.values()) + 1, max(rank.values()) + 1
        L, xh = self.line_h, self.xh
        avail = self.right - self.margin_x
        # links that cannot go straight down run in a lane beside the columns
        between = lambda a, b: any(col[n] == col[a] and rank[a] < rank[n] < rank[b] for n in nodes)
        plan = []
        for l in links:
            a, b, _ = l
            if is_back(l):
                plan.append("left" if col[a] == 0 else "right")
            elif col[a] == col[b]:
                plan.append("right" if between(a, b) else "down")
            elif col[b] > col[a]:
                plan.append("over")
            else:
                plan.append("join")
        nl, nr = plan.count("left"), plan.count("right")
        lane = xh * 1.9
        page = (self.bottom - self.first_base) / L + 0.9
        for k in (0.9, 0.82, 0.74, 0.66):
            cw = (avail - (nl + nr) * lane - (ncol - 1) * xh * 3.2) / ncol
            for n in nodes.values():
                lim = cw - xh * 2 * k
                if n["kind"] == "test":
                    lim = cw * 0.58
                elif n["kind"] == "io":
                    lim = cw - xh * 4 * k
                n["lines"] = self.wrap(n["text"], min(lim, xh * 13), k)
                tw, th = self.text_size(n["lines"], k)
                if n["kind"] == "test":
                    n["w"] = max(tw * 1.62, xh * 6)
                    n["h"] = min(max(th / (1 - tw / n["w"]) * 1.12, L * 1.5), n["w"] * 0.8 + th)
                else:
                    n["w"] = max(tw + xh * (3.6 if n["kind"] == "io" else 2.4) * k, xh * 5)
                    n["h"] = max(th + xh * 1.3, L * 0.95)
            rows = [max([n["h"] for i, n in nodes.items() if rank[i] == r]) for r in range(nrank)]
            gap = L * (0.85 if k > 0.8 else 0.7)
            total = sum(rows) + gap * (nrank - 1)
            if total / L + 0.4 <= page and all(n["w"] <= cw + 1 for n in nodes.values()):
                break
        else:
            raise SketchError("flowchart does not fit on a page: shorten the texts or split it")
        widths = [max([n["w"] for i, n in nodes.items() if col[i] == c] or [0]) for c in range(ncol)]
        full = sum(widths) + (ncol - 1) * xh * 3.2 + (nl + nr) * lane
        x = self.margin_x + (avail - full) / 2 + nl * lane
        cols = []
        for w in widths:
            cols.append(x + w / 2)
            x += w + xh * 3.2
        left, right = cols[0] - widths[0] / 2, cols[-1] + widths[-1] / 2
        y, ys = self.room(total / L + 0.4) + L * 0.1, []
        for h in rows:
            ys.append(y + h / 2)
            y += h + gap
        for i, n in nodes.items():
            n["x"], n["y"] = cols[col[i]], ys[rank[i]]
            cx, cy, w, h = n["x"], n["y"], n["w"] / 2, n["h"] / 2
            if n["kind"] == "step":
                self.poly([(cx - w, cy - h), (cx + w, cy - h), (cx + w, cy + h), (cx - w, cy + h)], n["ink"], closed=True)
            elif n["kind"] == "test":
                self.poly([(cx, cy - h), (cx + w, cy), (cx, cy + h), (cx - w, cy)], n["ink"], closed=True)
            elif n["kind"] == "io":
                s = xh * 0.7
                self.poly([(cx - w + s, cy - h), (cx + w + s * 0.3, cy - h), (cx + w - s, cy + h), (cx - w - s * 0.3, cy + h)], n["ink"], closed=True)
            else:
                arc = lambda sx, a0: [(cx + sx * (w - h) + h * math.cos(a0 + math.pi * q / 14), cy + h * math.sin(a0 + math.pi * q / 14)) for q in range(15)]
                self.free(arc(1, -math.pi / 2), 0.14, 0.8, n["ink"], self.ruled)
                self.free(arc(-1, math.pi / 2), 0.14, 0.8, n["ink"], self.ruled)
                if w > h:
                    self.line((cx - w + h, cy - h), (cx + w - h, cy - h), ink=n["ink"])
                    self.line((cx + w - h, cy + h), (cx - w + h, cy + h), ink=n["ink"])
            self.text_at(n["lines"], cx, cy, k, n["ink"])
        il = ir = 0
        for (a, b, label), how in zip(links, plan):
            p, q = nodes[a], nodes[b]
            lx, ly, al = p["x"] + xh * 0.6, p["y"] + p["h"] / 2 + xh * 1.5, "l"
            side_label = lambda s: (p["x"] + s * (p["w"] / 2 + xh * 0.4), p["y"] - xh * 0.6, "l" if s > 0 else "r")
            if how == "down":
                pts = [(p["x"], p["y"] + p["h"] / 2), (q["x"], q["y"] - q["h"] / 2)]
            elif how == "over":
                pts = [(p["x"] + p["w"] / 2, p["y"]), (q["x"], p["y"]), (q["x"], q["y"] - q["h"] / 2)]
                lx, ly, al = side_label(1)
                if rank[b] == rank[a]:
                    pts = [pts[0], (q["x"] - q["w"] / 2, q["y"])]
            elif how == "join":
                pts = [(p["x"], p["y"] + p["h"] / 2), (p["x"], q["y"]), (q["x"] + q["w"] / 2, q["y"])]
            else:
                s = -1 if how == "left" else 1
                if s < 0:
                    il += 1
                    e = left - il * lane
                else:
                    ir += 1
                    e = right + ir * lane
                pts = [(p["x"] + s * p["w"] / 2, p["y"]), (e, p["y"]), (e, q["y"]), (q["x"] + s * q["w"] / 2, q["y"])]
                lx, ly, al = side_label(s)
            self.poly(pts, head=True)
            if label:
                ink, label = self.ink_of(label)
                self.label(label, lx, ly, k * 0.9, al, ink)

    # ---------------------------------------------------------------- circuits
    TWO = ("wire", "resistor", "capacitor", "inductor", "battery", "vsource", "ac", "isource", "switch", "diode",
           "lamp", "ammeter", "voltmeter", "box")
    ONE = ("ground", "terminal", "dot", "label", "opamp")

    def dia_circuit(self, spec):
        _check(spec, self.TWO + self.ONE + ("resistors", "size"))
        parts, pts = [], []
        for kind, v in spec.pairs:
            if kind not in self.TWO + self.ONE:
                continue
            ink, v = self.ink_of(v)
            m = re.match(r"((?:\(\s*-?[\d.]+\s*,\s*-?[\d.]+\s*\)\s*)+)(.*)$", v)
            if not m:
                raise SketchError(f"{kind} needs grid points first, like (0,0) (2,0): {v}")
            ps, text = _points(m.group(1)), m.group(2).strip()
            if kind in self.ONE and len(ps) != 1 or kind in self.TWO and len(ps) < 2 or kind in self.TWO[1:] and len(ps) != 2:
                raise SketchError(f"wrong number of points for {kind}: {v}")
            if kind in self.TWO[1:] and math.dist(*ps) < 0.5:
                raise SketchError(f"{kind} is too short to draw: {v}")
            parts.append((kind, ps, text, ink))
            pts += ps
            if kind == "opamp":
                x, y = ps[0]
                pts += [(x - 1, y + 0.5), (x - 1, y - 0.5), (x + 1, y)]
        if not parts:
            raise SketchError("circuit has no parts")
        xh, L, k = self.xh, self.line_h, 0.85
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        # room for the texts that hang outside
        pad = [xh * 1.2, xh * 1.2]
        for kind, ps, text, _ in parts:
            tw = self.measure(self.parse_inline(text, {}), xh * k) if text else 0
            for side, edge in ((0, x0), (1, x1)):
                if all(p[0] == edge for p in ps):
                    pad[side] = max(pad[side], tw + xh * (1.1 if kind in ("terminal", "label", "dot") else 2.6))
        size = _num(spec.get("size", ["1"])[-1])
        avail = self.right - self.margin_x - sum(pad)
        g = min(avail / max(x1 - x0, 0.5), L * 1.9 * size)
        if g < xh * 2.6:
            raise SketchError("circuit is too wide for the page: use fewer grid columns")
        low = 1.0 if any(p[0] == "ground" and p[1][0][1] == y0 for p in parts) else 0.5
        h = (y1 - y0) * g / L + 0.9 + low
        top = self.room(h) + L * 0.8
        ox = self.margin_x + pad[0] + (avail - (x1 - x0) * g) / 2
        P = lambda p: (ox + (p[0] - x0) * g, top + (y1 - p[1]) * g)
        box = spec.get("resistors", ["zigzag"])[-1].lower() == "box"
        for kind, ps, text, ink in parts:
            q = [P(p) for p in ps]
            if kind == "wire":
                self.poly(q, ink)
                if text:
                    (ax, ay), (bx, by) = q[0], q[1]
                    self.label(text, (ax + bx) / 2, (ay + by) / 2 - xh * 0.6, k, "c", ink)
            elif kind in self.TWO:
                self._part("box" if kind == "resistor" and box else kind, q[0], q[1], text, ink, k, g,
                           ps[0][0] == ps[1][0] == x0)
            else:
                self._one(kind, q[0], text, ink, k, g, ps[0], (x0, x1))
        # dots where three or more wires meet
        ends = {}
        for kind, ps, _, _ in parts:
            if kind in self.TWO:
                for i, p in enumerate(ps):
                    ends[p] = ends.get(p, 0) + (2 if 0 < i < len(ps) - 1 else 1)
        for p in ends:
            for kind, ps, _, _ in parts:
                if kind == "wire":
                    for a, b in zip(ps, ps[1:]):
                        if p not in (a, b) and abs(math.dist(a, p) + math.dist(p, b) - math.dist(a, b)) < 1e-6:
                            ends[p] += 2
            if ends[p] >= 3:
                self.dot(*P(p))

    def _part(self, kind, a, b, text, ink, k, g, outer_left):
        xh = self.xh
        l = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / l, (b[1] - a[1]) / l
        B = {"capacitor": 0.5, "battery": 0.5, "vsource": 2.5, "ac": 2.5, "isource": 2.5, "lamp": 2.2, "ammeter": 2.4,
             "voltmeter": 2.4, "switch": 2.4, "diode": 1.5}.get(kind, 4.2) * xh
        B = min(B, l * 0.72)
        s0 = (l - B) / 2
        at = lambda t, n=0.0: (a[0] + ux * (s0 + t) - uy * n, a[1] + uy * (s0 + t) + ux * n)  # along, across
        self.line(a, at(0), ink=ink)
        self.line(at(B), b, ink=ink)
        half = xh * 0.75
        if kind == "resistor":
            n = 6
            z = [at(0)] + [at(B * (i + 0.5) / n, half * 0.8 * (-1 if i % 2 else 1)) for i in range(n)] + [at(B)]
            if self.ruled:
                self.poly(z, ink)
            else:
                self.free(z, 0.14, 1.0, ink)
        elif kind == "box":
            self.poly([at(0, -half * 0.8), at(B, -half * 0.8), at(B, half * 0.8), at(0, half * 0.8)], ink, closed=True)
        elif kind == "inductor":
            n, r = 4, B / 8
            up = -1 if ux >= 0 else 1
            c = []
            for i in range(n):
                for q in range(0 if i == 0 else 1, 13):
                    t = math.pi * q / 12
                    c.append(at(r * (2 * i + 1) - r * math.cos(t), up * r * 1.35 * math.sin(t)))
            self.free(c, 0.14, 0.8, ink, self.ruled)
        elif kind == "capacitor":
            for t in (0, B):
                self.line(at(t, -half * 1.1), at(t, half * 1.1), 0.16, ink, 1.0)
            half *= 1.1
        elif kind == "battery":  # + is the second point
            self.line(at(0, -half * 0.6), at(0, half * 0.6), 0.22, ink, 0.8)
            self.line(at(B, -half * 1.2), at(B, half * 1.2), 0.15, ink, 1.0)
            side = ux if abs(ux) > abs(uy) else (-uy if outer_left else uy)  # away from the text
            self.label("+", *self._mid(at(B + xh * 0.75, half * 1.1 * side)), 0.75, "c", ink)
            half *= 1.2
        elif kind in ("vsource", "ac", "isource", "lamp", "ammeter", "voltmeter"):
            r, c = B / 2, at(B / 2)
            self.ring(c[0], c[1], r, ink)
            if kind == "vsource":
                self.label("+", *self._mid(at(B * 0.74)), 0.8, "c", ink)
                self.label("-", *self._mid(at(B * 0.26)), 0.8, "c", ink)
            elif kind == "isource":
                self.poly([at(B * 0.2), at(B * 0.8)], ink, head=True)
            elif kind == "ac":
                self.free([(c[0] + r * 0.55 * (q / 10 - 1), c[1] - r * 0.32 * math.sin(math.pi * q / 10)) for q in range(21)], 0.13, 0.5, ink)
            elif kind == "lamp":
                d = r * 0.7
                self.line((c[0] - d, c[1] - d), (c[0] + d, c[1] + d), ink=ink)
                self.line((c[0] - d, c[1] + d), (c[0] + d, c[1] - d), ink=ink)
            else:
                self.label("A" if kind == "ammeter" else "V", *self._mid(c), 0.8, "c", ink)
            half = r
        elif kind == "switch":
            for t in (0, B):
                c = at(t)
                self.ring(c[0], c[1], xh * 0.16, ink, 0.12, False)
            self.line(at(xh * 0.1, -xh * 0.1), at(B * 0.9, -xh * 0.95), ink=ink)
            half = xh
        elif kind == "diode":  # conducts from the first point to the second
            self.poly([at(0, -half), at(0, half), at(B, 0)], ink, closed=True)
            self.line(at(0), at(B), 0.12, ink)
            self.line(at(B, -half), at(B, half), 0.16, ink)
        if text:
            c, m = at(B / 2), half + xh * 0.65
            if abs(ux) > abs(uy):
                self.label(text, c[0], c[1] - m, k, "c", ink)
            else:
                s = -1 if outer_left else 1
                self.label(text, c[0] + s * m, c[1] + xh * 0.45, k, "r" if s < 0 else "l", ink)

    def _mid(self, p):
        """Baseline that centres one character on p."""
        return p[0], p[1] + self.xh * 0.5

    def _one(self, kind, p, text, ink, k, g, gp, ext):
        xh, (x, y) = self.xh, p
        if kind == "ground":
            self.line((x, y), (x, y + xh * 0.8), ink=ink)
            for i, w in enumerate((1.0, 0.62, 0.28)):
                self.line((x - xh * w, y + xh * (0.8 + 0.42 * i)), (x + xh * w, y + xh * (0.8 + 0.42 * i)), ink=ink, amp=1.0)
            if text:
                self.label(text, x + xh * 1.4, y + xh * 1.6, k, "l", ink)
            return
        if kind == "terminal":
            self.ring(x, y, xh * 0.2, ink, 0.12, False)
        elif kind == "dot":
            self.dot(x, y, ink)
        elif kind == "opamp":  # inputs at (x-1, y+0.5) and (x-1, y-0.5), output at (x+1, y)
            l, r, t = x - g * 0.62, x + g * 0.62, g * 0.82
            self.poly([(l, y - t), (r, y), (l, y + t)], ink, closed=True)
            for s, c in ((-1, "-"), (1, "+")):
                self.line((x - g, y + s * g / 2), (l, y + s * g / 2), ink=ink)
                self.label(c, *self._mid((l + xh * 0.7, y + s * g / 2)), 0.9, "c", ink)
            self.line((r, y), (x + g, y), ink=ink)
            if text:
                self.label(text, x + g * 0.25, y - t * 0.75, k, "l", ink)
            return
        if text:
            if kind == "label":
                self.label(text, x, y + xh * 0.45, k, "c", ink)
            elif gp[0] == ext[0]:
                self.label(text, x - xh * 0.6, y + xh * 0.45, k, "r", ink)
            elif gp[0] == ext[1]:
                self.label(text, x + xh * 0.6, y + xh * 0.45, k, "l", ink)
            else:
                self.label(text, x, y - xh * 0.8, k, "c", ink)
