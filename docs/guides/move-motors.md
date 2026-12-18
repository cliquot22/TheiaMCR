# Move the motors

Focus, zoom and iris move by step number. Initialize the motor first (see [Connect and initialize](connect-and-initialize.md)).

## Absolute move: go to a step

```python
MCR.focus.moveAbs(4000)     # focus to step 4000
MCR.zoom.moveAbs(1500)      # zoom to step 1500
MCR.iris.moveAbs(40)        # iris to step 40 (0 is open)
```

Focus and zoom go to the PI home switch first and then to the target. The iris goes to its open stop first. The result is the same position whatever the starting point, so this is the most repeatable move.

## Relative move: move by a number of steps

```python
MCR.focus.moveRel(-500)                     # toward step 0 (near)
MCR.focus.moveRel(500)                      # toward maxSteps (far)
MCR.zoom.moveRel(-200, correctForBL=False)  # no backlash correction
```

The sign sets the direction. Positive steps always go toward `maxSteps`:

| Motor | Positive steps | Negative steps |
|---|---|---|
| focus | far | near |
| zoom | wide | tele |
| iris | close | open |

`moveRel(0)` does nothing and returns `0`.
The motor PI home position could be high or low.  Check the motor specifications.

**Backlash correction** is on by default. When focus or zoom moves toward the PI, it goes up to 60 steps past the target and comes back, so every position is reached from the same direction. Near the PI the overshoot is shorter, so it doesn't pass the PI. Moves away from the PI, and iris moves, go straight to the target.

## Check the result

Every move waits until the board replies, then returns `0` (`ERR_OK`) or a negative [error code](../reference/python-api.md#error-codes):

```python
import TheiaMCR.errList as err

result = MCR.focus.moveAbs(4000)
if result == err.ERR_OK:
    print('Focus at step', MCR.focus.currentStep)
else:
    print('Move failed:', err.decipher(result))
    MCR.focus.home()        # the position is unknown after a failed move
```

| Result | Meaning |
|---|---|
| `0` `ERR_OK` | The board reported that the move is done |
| `-62` `ERR_BAD_MOVE` | The board reported a failed move or didn't reply. Call `home()` before moving again |
| `-69` `ERR_RANGE` | The value is not a number or is out of range. Nothing was sent |
| `-24` `ERR_NOT_INIT` | The motor is not initialized |
| `-73` `ERR_NOT_SUPPORTED` | The IRC motor can't do this move |

When a move fails, the module checks the connection and reopens the serial port if needed. If the connection works, an absolute move (`moveAbs()`, `home()`) is sent once more. A relative move (`moveRel()`) is not repeated, because it may have run although the board's reply was lost; call `home()` or `moveAbs()` to get a known position.

## Ranges

| Value | Range | Outside the range |
|---|---|---|
| `moveAbs` step | 0 – `maxSteps` | Below 0 or above 10000: `ERR_RANGE`. From `maxSteps` to 10000: moves to `maxSteps` |
| `moveRel` steps | −10000 – +10000 | `ERR_RANGE` |

With the PI limit on (the default), `moveRel()` shortens a move that would pass the PI, step 0 or `maxSteps`, logs a warning and returns `0`. Read `currentStep` to see where the motor is. Floats are rounded.

To change the speed, see [Motor settings](motor-settings.md#speed).

## Past the PI

Keep `moveAbs()` targets for focus and zoom on the working side of the PI: up to `PIStep` if `PISide` is `1`, or from `PIStep` if it is `-1`.

> [!WARNING]
> `moveAbs()` with a target past the PI returns `0` and sets `currentStep` to the target, even with the limit on, so `currentStep` may not match the lens. The PI is outside the design range of the motors, so there should be no reason to move past it. See [Motor settings: PI limit](motor-settings.md#pi-limit).

## See also

- [Python API: Motors](../reference/python-api.md#motors)
