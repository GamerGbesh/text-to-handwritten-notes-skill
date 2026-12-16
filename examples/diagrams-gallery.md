### 1. Function plot
```plot
x: -6.3 6.3
xstep: 2
ylabel: y
curve: sin(x) | sin x
curve: cos(x) | cos x
```
### 2. Straight lines and points
```plot
xlabel: t (s)
ylabel: v (m/s)
line: (0,0) (4,12) (9,12) (12,0)
points: (2,6) (6,12)
```
### 3. Circles
```plot
circle: (0,0) 2
circle: (1,1) 1.5
mark: (1,1) C
```
### 4. Polar plot
```polar
curve: 1 + cos(t) | r = 1 + cos t
curve: 2cos(2t) | r = 2 cos 2t
```
### 5. Bar chart
```bar
xlabel: Day
ylabel: Sales
bars: Mon 12, Tue 15, Wed 9, Thu 18 | week 1
bars: Mon 10, Tue 11, Wed 14, Thu 16 | week 2
```
### 6. Histogram
```histogram
classes: 0-10 4, 10-20 9, 20-30 14, 30-40 8, 40-50 3
xlabel: Marks
fill: hatch
```
### 7. Pie chart
```pie
fill: hatch
slices: Rent 40, Food 25, Transport 15, Data 12, Other 8
```
### 8. Bode plot
```bode
tf: 200/((s+1)(s+20))
```
### 9. Nyquist plot
```nyquist
tf: 10/((s+1)(s+2)(s+3))
```
### 10. Root locus
```rootlocus
tf: 1/(s(s+2)(s+4))
```
### 11. Block diagram
```block
path: R(s) -> (+) -> E(s) -> [$G_c(s)$] -> (+) -> [$\frac{1}{s+2}$] -> * -> Y(s)
input: D(s) -> s2
feedback: t1 -> [H(s)] -> s1
```
### 12. Circuits
```circuit
vsource: (0,0) (0,2) 10 V
switch: (0,2) (2,2) S
resistor: (2,2) (4,2) $R_1$
capacitor: (4,2) (4,0) C
inductor: (4,2) (6,2) L
resistor: (6,2) (6,0) $R_2$
wire: (0,0) (6,0)
ground: (3,0)
```
```circuit
opamp: (4,1)
terminal: (0,1.5) $V_{in}$
resistor: (0,1.5) (2,1.5) $R_1$
wire: (2,1.5) (3,1.5)
wire: (2,1.5) (2,3) (3,3)
resistor: (3,3) (5,3) $R_f$
wire: (5,3) (5.5,3) (5.5,1)
wire: (5,1) (5.5,1) (6.5,1)
terminal: (6.5,1) $V_{out}$
wire: (3,0.5) (2.5,0.5) (2.5,0)
ground: (2.5,0)
```
### 13. Flowchart
```flow
a: (Start)
b: /Read n/
c: <n > 0?>
d: [sum = sum + n]
e: [Print error]
f: /Print sum/
g: (Stop)
link: a -> b -> c
link: c -> d | yes
link: c -> e | no
link: d -> f -> g
link: e -> g
```
### 14. Ruler: block diagram
```block
ruler: yes
path: R(s) -> (+) -> [G(s)] -> * -> C(s)
feedback: t1 -> [H(s)] -> s1
```
### 15. Ruler: straight-line graph
```plot
ruler: yes
xlabel: t (s)
ylabel: v (m/s)
line: (0,0) (4,12) (9,12) (12,0)
```
### 16. Ruler: circuit
```circuit
ruler: yes
resistors: box
battery: (0,0) (0,2) 9 V
ammeter: (0,2) (2,2)
resistor: (2,2) (4,2) $R_1$
lamp: (4,2) (4,0) L
wire: (4,0) (0,0)
```
### 17. With a grid
```plot
grid: yes
x: 0 5
xlabel: t (s)
ylabel: y(t)
curve: 1 - exp(-x)
```
### 18. Colours, when asked
```plot
x: -6.3 6.3
xstep: 2
ylabel: y
curve: {red} sin(x) | sin x
curve: {green} cos(x) | cos x
```
### 19. Table
| $\omega$ (rad/s) | Mag (dB) | Phase (deg) |
|---|---|---|
| 0.1 | 19.96 | -6.0 |
| 1 | 16.98 | -47.9 |
| 20 | -9.04 | -132.1 |
