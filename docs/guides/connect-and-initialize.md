# Connect and initialize

Open the board, then initialize each motor you use. By default, initializing focus, zoom or iris also moves it to its home position, so the module knows where it is.

## 1. Open the board

```python
import TheiaMCR

MCR = TheiaMCR.MCRControl('COM4')     # '/dev/ttyUSB0' on Linux
if not MCR.boardInitialized:
    print('No MCR board on COM4')
    MCR.close()                       # release the port before trying again
```

`MCRControl` opens the serial port and checks that an MCR board with firmware 5.x or later replies. It doesn't raise an exception if this fails: `boardInitialized` is `False` and the log says why (see [Troubleshooting](troubleshooting.md)).

There is one `MCRControl` per port. Calling it again for a connected board returns the same object, and the new arguments are ignored. For a second board, use its own port name.

Optional arguments set up logging (see [Logging](logging.md)):

<!-- signature -->
```python
MCRControl(serialPortName, moduleDebugLevel=False, communicationDebugLevel=False, logFiles=True)
```

## 2. Initialize the motors

Use the step count and PI (home switch) position for your lens from the lens specification or [Lens parameters](../lens-parameters.md):

```python
# TL1250 lens
ok = (MCR.focusInit(steps=8390, pi=7959)    # moves to the PI
      and MCR.zoomInit(steps=3227, pi=3119)
      and MCR.irisInit(steps=75)            # moves to step 0 (open)
      and MCR.IRCInit())                    # does not move
if not ok:
    print('Motor initialization failed')
```

Until a motor is initialized, its functions only log an error and return `-24` (`ERR_NOT_INIT`).

### Check that homing worked

The init functions return `True` when the board accepts the motor setup, **even if the homing move then fails**. To check the move, initialize without moving and call `home()`:

```python
import TheiaMCR.errList as err

if MCR.focusInit(steps=8390, pi=7959, move=False):
    if MCR.focus.home() == err.ERR_OK:
        print('Focus is at its home position, step', MCR.focus.currentStep)
    else:
        print('Focus did not reach its home position')
```

### Options

| Want to... | Call |
|---|---|
| Initialize without moving (you will call `home()` later) | `MCR.focusInit(8390, 7959, move=False)` |
| Home at a different speed | `MCR.focusInit(8390, 7959, homingSpeed=800)` (focus, zoom 200 – 2000 pps, iris 10 – 200 pps) |
| Home again later | `MCR.focus.home()` |

Without `homingSpeed`, the log shows the harmless warning `Requested speed (-1) is outside range` and the default is used (focus and zoom 1200 pps, iris 100 pps). The homing speed is only used to reach the home position. Moves after that use the normal motor speed.

> [!NOTE]
> Each init function writes the motor's step count, limit stop and speed range to the board. This replaces values written earlier with [`writeMotorSetup()`](motor-settings.md#motor-setup-stored-on-the-board).

## 3. Close

```python
import gc

MCR.close()
del MCR         # with gc.collect(), makes sure Windows releases the COM port
gc.collect()
```

`close()` closes the serial port and the log files. Afterwards, create a new `MCRControl` to connect again.

## See also

- [Python API: MCRControl](../reference/python-api.md#mcrcontrol)
- [Move the motors](move-motors.md)
