# Diagram blocks

A diagram is a fenced block with one `key: value` per line. A wrong block stops the render with a `diagram: ...` message that says what to fix.

## Keys for every block

| key | effect |
|---|---|
| `ruler: yes` | straight lines along a ruler, circles with a compass (default: freehand) |
| `axes: freehand` | axes without a ruler (default: ruled) |
| `grid: yes` | thin grid lines, on blocks that have axes (default: none) |

**Colour:** everything is in the page's one ink unless you say otherwise. Only when the user asks for colours, put `{red}` in front of a value: `curve: {red} sin(x)`. Colours: black, blue, red, green, purple, pencil. Works on curves, lines, points, marks, circles, `tf`, bars, slices, blocks, flowchart shapes and circuit parts. `| name` after a curve, circle or bars line adds a legend entry; named curves in the same ink are told apart by solid, dashed and long-dashed lines.

Text takes the usual inline markup and `$...$`. `height:` is in lines of paper.

## plot

```
x: -6 6                      range (also y:)
xlabel: t (s)                also ylabel, xstep, ystep, xscale: log
curve: sin(x) | sin x        formula in x; repeat for more curves
line: (0,0) (4,12) (9,12)    straight pieces
points: (2,6) (6,12)         crosses
mark: (1,0.63) 63%           one labelled cross
note: (3,10) braking          words at a point, no cross (only if asked)
circle: (0,0) 2              centre, radius; makes both scales equal
aspect: equal                equal scales without a circle
```

Functions: `sin cos tan atan exp sqrt ln log abs pi e`; `log` is base 10. Formulas are read as typed: `2x^2 - 3`.

## polar

`curve: 1 + cos(t)` is r as a function of t (or `theta`) in radians; a negative r is plotted on the opposite side. Optional: `t: 0 6.283`, `rmax`, `rstep`.

## bar, histogram, pie

```
bars: Mon 12, Tue 15, Wed 9 | week 1     repeat the line for grouped bars (same names)
fill: hatch                              or none; values: yes writes the numbers on top
```
```
data: 3 4 4 5 7 8 12                     raw values; optional bins, width, start
classes: 0-10 4, 10-20 9, 20-40 6        or ready-made classes
color: red                               only if asked
```
Unequal classes are drawn as frequency density, so each area gives the frequency. A value on a class edge counts in the class to its right.
```
slices: Rent 40, Food 25, Other 35
show: percent                            or value, none
fill: hatch                              shade the slices (default: none)
```

## bode, nyquist, rootlocus

All take `tf:`, typed with `s`, numbers, `+ - * / ^` and brackets: `tf: 20(s+2)/((s+1)(s+10))`.

- **bode:** straight-line magnitude with corners marked, then exact phase. `show: asymptote|actual|both` (keep the default unless asked), `w: 0.1 1000`, `corners: no`. Only if asked: `slopes: yes` writes the slope on each piece, `parts: yes` adds the phase of each pole and zero as dashed lines, `note: (x,y) text` writes on the magnitude plot.
- **nyquist:** solid for positive frequencies, dashed for negative (`mirror: no` hides it), with -1 marked. With poles on the imaginary axis the curve is cut where it leaves the frame, and the closing arc at infinity is not drawn: say so in the text if it matters. `x:` and `y:` set the window.
- **rootlocus:** for 1 + K G(s) = 0 with K from 0 to infinity. Poles x, zeros o, asymptotes dashed (`asymptotes: no`), crossings of the imaginary axis labelled. `x:` and `y:` set the window.

## block

```
path: R(s) -> (+) -> E(s) -> [$G_c(s)$] -> (+) -> [$\frac{1}{s+2}$] -> * -> Y(s)
feedback: t1 -> [H(s)] -> s1
forward: t1 -> [F(s)] -> s2
input: D(s) -> s2
```

- `[text]` block, `(+)` or `(-)` summing junction (the sign of the main signal), `*` takeoff point, plain text a signal name.
- Junctions are named `s1, s2, ...` and takeoff points `t1, t2, ...` from left to right, or name them: `err:(+)`.
- `feedback` runs below from a takeoff point to a junction, minus by default; `forward` runs above and `input` comes in from above, plus by default. End with `+` or `-` to change it: `-> s1 +`. No block between the two ends gives unity feedback.

## flow

```
a: (Start)
b: /Read n/
c: <n > 0?>
d: [Add n to the sum]
e: (Stop)
link: a -> b -> c
link: c -> d | yes
link: c -> e | no
link: d -> b
```

`(start or end)`, `[step]`, `<question>`, `/input or output/`. The first link out of a shape goes down, the next one to the right, and a link back up runs along the side as a loop. One page at most.

## circuit

Parts sit on a grid, x to the right and y up, about 2 units apart. Two-ended parts need two points and then the label.

```
vsource: (0,0) (0,2) 10 V
resistor: (0,2) (2,2) $R_1$
capacitor: (2,2) (2,0) C
wire: (0,0) (2,0)
ground: (1,0)
```

- **Two points:** `wire` (or more points), `resistor`, `capacitor`, `inductor`, `battery`, `vsource`, `ac`, `isource`, `switch`, `diode`, `lamp`, `ammeter`, `voltmeter`, `box` (any labelled impedance).
- **Direction:** the second point is the + side of `battery` and `vsource`, and where the arrow of `isource` and `diode` points.
- **One point:** `ground`, `terminal`, `dot`, `label`, and `opamp`, whose inputs are at (x-1, y+0.5) for - and (x-1, y-0.5) for +, with the output at (x+1, y).
- `resistors: box` draws rectangles instead of zigzags. `size: 1.3` makes everything bigger.
- Dots are added where three or more parts meet. There are no transistors or logic gates.
