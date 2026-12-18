# Lens parameters

The motor init functions need the lens's step counts and PI (home switch) positions. They are in the lens specification sheet.

| Lens | SN prefix | Focus | Zoom | Iris |
|---|---|---|---|---|
| TL1250 (-N) | TW60, TW90 | `focusInit(8390, 7959)` | `zoomInit(3227, 3119)` | `irisInit(75)` |
| TL410 (-R) | TW50, TW80 | `focusInit(9353, 8652)` | `zoomInit(4073, 154)` | `irisInit(75)` |

```python
# TL410 lens
MCR.focusInit(steps=9353, pi=8652)
MCR.zoomInit(steps=4073, pi=154)
MCR.irisInit(steps=75)
MCR.IRCInit()
```

## What the numbers mean

```text
step 0                                      PIStep       maxSteps
  |--------------------------------------------|-------------|
hard stop                                  PI switch     hard stop
```

- `steps` (`maxSteps`): the full range of travel. The hard stops are at step 0 and just past `maxSteps`.
- `pi` (`PIStep`): the step number of the photo interrupter (PI), the home switch. After homing, `currentStep` is set to this value.
- `PISide`: worked out from the two numbers. `1` if the PI is nearer the high end (focus, and TL1250 zoom), `-1` if it is nearer step 0 (TL410 zoom).

For focus and zoom, higher step numbers are toward far and wide, and lower numbers toward near and tele. For the iris, step 0 is open. The iris has no PI.

Reaching a hard stop makes `currentStep` wrong. Call `home()` to recover.

For a lens not in this table, use the numbers from its specification sheet, or contact [Theia Technologies](https://www.theiatech.com).
