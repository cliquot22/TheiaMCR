# Motor settings

Most programs don't need these. They change the speeds, the PI limit, or the motor setup stored on the board.

## Speed

```python
MCR.focus.setMotorSpeed(800)      # speed for focus moves
MCR.focus.setHomingSpeed(600)     # speed for focus.home()
MCR.iris.setMotorSpeed(50)
```

| Motor | Range (pps) | Default |
|---|---|---|
| focus, zoom | 200 – 2000 | 1200 |
| iris | 10 – 200 | 100 |

Both functions return `0`, or `-69` (`ERR_RANGE`) if the speed is out of range. The speed is kept in the module, not on the board, and is set back to the default when the motor is initialized.

- `moveAbs()` uses the motor speed for the whole move, including the part to the home position.
- The homing speed is used by `home()` and when a motor is initialized. Moves after that use the motor speed.
- `focusInit()` and `zoomInit()` store a speed range of 100 – 1500 pps on the board. The module accepts up to 2000 pps, but speeds above 1500 are outside that stored range (see [Motor setup stored on the board](#motor-setup-stored-on-the-board)).

## PI limit

By default focus and zoom stop at the PI home switch. The PI is outside the design range of the motors, so there should be no reason to move past it. Leave the limit on in normal use.

For tests that do need to go past the PI, turn the limit off and use relative moves:

```python
MCR.focus.home()
MCR.focus.setRespectLimits(False)              # allow travel past the PI
MCR.focus.moveRel(100, correctForBL=False)     # 100 steps past the PI
# ...
MCR.focus.setRespectLimits(True)
MCR.focus.home()
```

Turn off backlash correction for these moves, because it goes up to 60 steps past the target, toward the hard stop. For a lens with the PI at the low end (TL410 zoom), use negative steps to go past it.

> [!WARNING]
> With the limit off, the motor can reach the hard stops. Then `currentStep` is wrong. Call `home()` to recover.

`setRespectLimits()` also changes the limit stop setting on the board, until you change it again or initialize the motor. It returns the new setting, or `None` for the iris and IRC, which have no PI. `home()` and `moveAbs()` turn the limit on for the move by way of the PI and then restore your setting (`moveAbs()` restores it before any move past the PI).

## Motor setup stored on the board

Each motor's type, limit stops, step count and speed range are stored in the board memory:

```python
ok, motorType, wideFar, teleNear, maxSteps, minSpeed, maxSpeed, error = MCR.zoom.readMotorSetup()
if ok:
    print(f'Zoom: {maxSteps} steps, {minSpeed}-{maxSpeed} pps')
```

| Value | Description |
|---|---|
| `ok` | `True` if the board returned a valid reply |
| `motorType` | `0` stepper, `1` DC |
| `wideFar` / `teleNear` | Limit stop used at the high (`maxSteps`) end / at the low (step 0) end<br>See the specification or lens setup for PI position relative to `maxSteps`. |
| `maxSteps`, `minSpeed`, `maxSpeed` | Values stored on the board |
| `error` | `0`, or an [error code](../reference/python-api.md#error-codes) |

Initialize the motor first. Before that, `readMotorSetup()` returns only the number `-24` (`ERR_NOT_INIT`).

> [!CAUTION]
> `writeMotorSetup()` changes the board memory, and the values stay after a power cycle. Wrong values can stop the lens moving correctly. Read the setup first and only change what you need.

```python
ok, motorType, wideFar, teleNear, maxSteps, minSpeed, maxSpeed, error = MCR.zoom.readMotorSetup()
if ok:
    MCR.zoom.writeMotorSetup(wideFar, teleNear, maxSteps, 200, maxSpeed)     # change only minSpeed
```

The motor init functions write their own values, so call `writeMotorSetup()` after them, each time.

## Communication path

`MCR.MCRBoard.setCommunicationPath()` changes the board from USB to UART or I2C.

> [!CAUTION]
> This module only works over USB. After a change to UART or I2C it can't reach the board until it is set back to USB protocol by a command over UART or I2C (see the operator's manual at [theiatech.com/mcr](https://theiatech.com/mcr)).

```python
import time

MCR.MCRBoard.setCommunicationPath('USB')    # 'USB', 'UART' or 'I2C'
time.sleep(1)                               # the board restarts (more than 700 ms)
```

## See also

- [Python API: Motors](../reference/python-api.md#motors)
