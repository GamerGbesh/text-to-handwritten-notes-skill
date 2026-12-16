### Table and Bode plot
| $\omega$ (rad/s) | Asym. (dB) | Actual (dB) | Phase (deg) |
|---|---|---|---|
| 0.1 | 20.00 | 19.96 | -6.0 |
| 1 | 20.00 | 16.98 | -47.9 |
| 20 | -6.02 | -9.04 | -132.1 |
| 100 | -33.98 | -34.15 | -168.1 |
```bode
tf: 200/((s+1)(s+20))
```

### Step response
```plot
x: 0 5
xlabel: t (s)
ylabel: y(t)
curve: 1 - exp(-x)
mark: (1, 0.632) 63.2%
```
Values read from the plot:
| t | y(t) | $\frac{y}{K}$ |
|---|---|---|
| 1 | 0.632 | $\frac{63}{100}$ |
| 2 | 0.865 | $\frac{86}{100}$ |

### Straight lines and points
```plot
xlabel: x
ylabel: y
line: (-2,-3) (0,1) (3,4)
points: (1,-2) (2,-1)
```
