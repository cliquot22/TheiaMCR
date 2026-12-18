# Python API reference

```python
import TheiaMCR
```

For how-to guides, see the [documentation index](../README.md#guides-by-task).

- **[MCRControl](#mcrcontrol)**: one board connection and its motors
- **[MCRBoard](#mcrboard)**: board information and communication path
- **[Motors](#motors)**: `focus`, `zoom`, `iris` and `IRC`
- **[Error codes](#error-codes)** and the [error list](#error-list)
- **[Other names](#other-names)**: logger, version, log file handler, deprecated functions

**Conventions**

- **Errors:** functions don't raise exceptions for invalid inputs or communication problems. They return an error value, log a message and, for board errors, add to the [error list](#error-list).
- **Not initialized:** functions of a motor that isn't initialized, and of `MCRBoard` if the board isn't initialized, return `-24` (`ERR_NOT_INIT`), whatever their normal return type.
- **Inputs** are checked before anything is sent. Numbers can be `int` or `float` (rounded). Strings, `None`, NaN and infinity are rejected.
- **Moves** wait until the board reports that the move is done.
- **Threads:** not thread-safe. See [Thread safety](../guides/troubleshooting.md#thread-safety).

---

## MCRControl

| Member | Description |
|---|---|
| [`MCRControl(...)`](#constructor) | Open the board |
| [`focusInit`, `zoomInit`](#focusinit-zoominit) | Initialize focus or zoom and home it |
| [`irisInit`](#irisinit) | Initialize the iris and open it |
| [`IRCInit`](#ircinit) | Initialize the IR-cut filter |
| [`checkBoardCommunication`](#checkboardcommunication) | Check and recover the connection |
| [`closeLogFiles`](#closelogfiles) | Stop writing the log files |
| [`close`](#close) | Close the serial port |
| `focus`, `zoom`, `iris`, `IRC` | The four [motors](#motors) |
| `MCRBoard` | The [board functions](#mcrboard) |

### Constructor

<!-- signature -->
```python
MCRControl(serialPortName, moduleDebugLevel=False, communicationDebugLevel=False, logFiles=True)
```

Opens the serial port and checks that an MCR board with firmware 5.x or later replies. Check `boardInitialized` afterwards. If it is `False`, call `close()` before trying again.

| Parameter | Default | Description |
|---|---|---|
| `serialPortName` | | e.g. `'COM4'` or `'/dev/ttyUSB0'`. Not case sensitive on Windows |
| `moduleDebugLevel` | `False` | Show DEBUG messages in the console ([Logging](../guides/logging.md)) |
| `communicationDebugLevel` | `False` | Also log every command and reply. Applies to all boards |
| `logFiles` | `True` | Write the log to files |

There is one object per port. Calling `MCRControl` again for a connected board returns the same object.

**Variables** (read only)

| Variable | Description |
|---|---|
| `boardInitialized` | `True` if the port is open and the board replied when it was opened |
| `boardCommunicationState` | `True` if the last command got a reply |
| `boardCommunicationRestarts` | How often the serial port was reopened |
| `serialPortName` | Port name |
| `MCRInitialized` | Class variable: `True` if the most recently created object initialized. With several boards use `boardInitialized` |

### focusInit, zoomInit

<!-- signature -->
```python
focusInit(steps, pi, move=True, accel=0, homingSpeed=-1, slowHome=None)
zoomInit(steps, pi, move=True, accel=0, homingSpeed=-1, slowHome=None)
```

Initialize the focus or zoom motor and, by default, move it to the PI home position. Writes the motor's setup to the board.

| Parameter | Default | Description |
|---|---|---|
| `steps` | | Total steps, 0 – 65535 ([Lens parameters](../lens-parameters.md)) |
| `pi` | | PI home switch step, 0 – `steps` |
| `move` | `True` | Home now. With `False`, `currentStep` is 0 until `home()` |
| `accel` | `0` | Reserved. Not sent to the board |
| `homingSpeed` | `-1` | 200 – 2000 pps. Any other value logs a warning and uses 1200 |
| `slowHome` | `None` | Deprecated, ignored |

**Returns** `True` if the motor was initialized. `False` if the board isn't initialized, a parameter is out of range, or the board rejected the setup. A failed homing move doesn't change the result. See [Check that homing worked](../guides/connect-and-initialize.md#check-that-homing-worked).

### irisInit

<!-- signature -->
```python
irisInit(steps, move=True, homingSpeed=-1)
```

Initialize the iris and, by default, move it to step 0 (open). The iris has no PI. `homingSpeed` is 10 – 200 pps. Any other value logs a warning and uses 100. Returns as `focusInit`.

### IRCInit

<!-- signature -->
```python
IRCInit()
```

Initialize the IR-cut filter motor, without moving it. Returns `True`, or `False` if the board isn't initialized or rejected the setup.

### checkBoardCommunication

<!-- signature -->
```python
checkBoardCommunication()
```

Asks the board for a reply and, if there is none, reopens the serial port. Returns `True` if the board replied **or** the port was reopened. Call it again to confirm that the board replies. See [Reconnect after a USB disconnect](../guides/troubleshooting.md#reconnect-after-a-usb-disconnect).

### closeLogFiles

<!-- signature -->
```python
closeLogFiles()
```

Stops writing the log files. Console output continues. To write files again, close this object and create a new one.

### close

<!-- signature -->
```python
close()
```

Closes the serial port and the log files. To connect again, create a new object.

---

## MCRBoard

Use `MCR.MCRBoard`, created by `MCRControl()`.

### readFWRevision

<!-- signature -->
```python
readFWRevision()
```

Returns the firmware revision, e.g. `'5.3.1.0.0'` (each part is hexadecimal), or `''` if the board didn't reply correctly.

### readBoardSN

<!-- signature -->
```python
readBoardSN()
```

Returns the serial number, e.g. `'055-001234'`, or `''` if the board didn't reply correctly.

### setCommunicationPath

<!-- signature -->
```python
setCommunicationPath(path)
```

Changes the board's connection: `'I2C'` or `0`, `'USB'` or `1`, `'UART'` or `2`. The board restarts, which takes more than 700 ms. **With UART or I2C this module can't reach the board until the board is set back to USB protocol from within UART or I2C.** Returns `True` if the command was sent (the board doesn't confirm it), or `False` for an invalid path. See [Motor settings](../guides/motor-settings.md#communication-path).

---

## Motors

Use `MCR.focus`, `MCR.zoom`, `MCR.iris` and `MCR.IRC`, after calling their init functions.

| Function | Focus/zoom | Iris | IRC | Description |
|---|:-:|:-:|:-:|---|
| [`home`](#home) | ✓ | ✓ | | Go to the home position |
| [`moveAbs`](#moveabs) | ✓ | ✓ | | Go to a step |
| [`moveRel`](#moverel) | ✓ | ✓ | | Move by a number of steps |
| [`state`](#state) | | | ✓ | Switch the IR filter |
| [`setMotorSpeed`](#setmotorspeed-sethomingspeed) | ✓ | ✓ | | Speed for moves |
| [`setHomingSpeed`](#setmotorspeed-sethomingspeed) | ✓ | ✓ | | Speed for homing |
| [`setRespectLimits`](#setrespectlimits) | ✓ | | | PI limit on or off |
| [`readMotorSetup`](#readmotorsetup) | ✓ | ✓ | ✓ | Read the setup stored on the board |
| [`writeMotorSetup`](#writemotorsetup) | ✓ | ✓ | ✓ | Write the setup stored on the board |

### home

<!-- signature -->
```python
home()
```

Focus and zoom go to the PI switch at `homingSpeed`, backing away first if past it, and `currentStep` is set to `PIStep`. If the PI limit was off, it is turned on for the move and then off again. The iris goes to step 0 at `homingSpeed`. Moves after homing use `currentSpeed`.

**Returns** `ERR_OK`, `ERR_BAD_MOVE`, or `ERR_NOT_SUPPORTED` (IRC).

### moveAbs

<!-- signature -->
```python
moveAbs(step)
```

Go to `step`, 0 – `maxSteps`. Focus and zoom go to the PI first, and the iris to its open stop. A higher step up to 10000 is changed to `maxSteps`. If the PI limit is off, it is turned on for the move to the PI and off again afterwards. Keep focus and zoom targets on the near side of the PI. See [Past the PI](../guides/move-motors.md#past-the-pi).

**Returns** `ERR_OK`, `ERR_BAD_MOVE` (then call `home()`), `ERR_RANGE` (nothing was sent), or `ERR_NOT_SUPPORTED` (IRC).

### moveRel

<!-- signature -->
```python
moveRel(steps, correctForBL=True)
```

Move by `steps`, −10000 – +10000. Positive is toward `maxSteps`. `0` does nothing. With the PI limit on, the move is shortened to stay between the hard stops and on the near side of the PI. With it off, the move isn't shortened.

With `correctForBL`, focus and zoom moves toward the PI go up to 60 steps past the target and come back.

A failed move is not sent again, because it may have run although the board's reply was lost; call `home()` or `moveAbs()` to get a known position.

**Returns** as `moveAbs`.

### state

<!-- signature -->
```python
state(state)
```

IRC only. `1` = visible (IR-cut), `2` = clear. Returns the new state, or `ERR_BAD_MOVE`, `ERR_RANGE` or `ERR_NOT_SUPPORTED` (other motors). See [Switch the IR filter](../guides/ir-filter.md).

### setMotorSpeed, setHomingSpeed

<!-- signature -->
```python
setMotorSpeed(speed)
setHomingSpeed(speed)
```

Set `currentSpeed` (for moves) or `homingSpeed` (for `home()`): focus and zoom 200 – 2000 pps, iris 10 – 200 pps. They are kept in the module, not on the board. Neither has any effect on the IRC. Return `ERR_OK` or `ERR_RANGE`.

### setRespectLimits

<!-- signature -->
```python
setRespectLimits(state)
```

Focus and zoom only. `True` stops the motor at the PI, and `False` lets it go past. The PI is outside the design range of the motors, so leave this on in normal use. Also changes the limit stop setting on the board. Returns the current setting, or `None` for the iris and IRC. See [Motor settings](../guides/motor-settings.md#pi-limit).

### readMotorSetup

<!-- signature -->
```python
readMotorSetup()
```

Returns the tuple `(success, motorType, useWideFarStop, useTeleNearStop, maxSteps, minSpeed, maxSpeed, error)` from the board memory. If `success` is `False`, the numbers are `-1`, the stops are `False` and `error` is an error code. See [Motor settings](../guides/motor-settings.md#motor-setup-stored-on-the-board).

### writeMotorSetup

<!-- signature -->
```python
writeMotorSetup(useWideFarStop, useTeleNearStop, maxSteps, minSpeed, maxSpeed)
```

**Writes the board memory** (kept after a power cycle, until the motor is initialized again). The numbers are 1 – 65535. Returns `True` if the board confirmed. Read the setup first and only change what you need.

### Motor variables

Read freely. Change them only through the functions.

| Variable | Description |
|---|---|
| `initialized` | `True` after a successful init |
| `currentStep` | Current step, as counted by the module |
| `maxSteps` | Total steps |
| `PIStep` | PI home switch step (0 for the iris) |
| `PISide` | `1` = PI nearer the high end, `-1` = nearer step 0 |
| `currentSpeed` | Speed for moves (pps) |
| `homingSpeed` | Speed for `home()` (pps) |
| `respectLimits` | `True` if focus and zoom stop at the PI |
| `motorID` | Board motor number: 1 focus, 2 zoom, 3 iris, 4 IRC |

---

## Error codes

In `TheiaMCR.errList`, and also directly in `TheiaMCR`, e.g. `TheiaMCR.ERR_OK`:

| Constant | Value | Meaning |
|---|---|---|
| `ERR_OK` | 0 | No error |
| `ERR_NOT_INIT` | -24 | Board or motor not initialized |
| `ERR_NO_COMMUNICATION` | -31 | No reply, or an invalid reply, from the board |
| `ERR_MOVE_TIMEOUT` | -32 | Not used at present |
| `ERR_BAD_MOVE` | -62 | The move failed |
| `ERR_SERIAL_PORT` | -64 | Serial port not open, or the connection was lost |
| `ERR_RANGE` | -69 | Parameter out of range or not a number |
| `ERR_DEPRICATED` | -72 | Not used at present |
| `ERR_NOT_SUPPORTED` | -73 | Function not supported by this motor |

## Error list

Errors are added to the list `TheiaMCR.errList.finalError` as `[error code, module number, line number]`. The list keeps the last 100 errors.

| Function | Description |
|---|---|
| `TheiaMCR.decipher(errNum)` | Description of an error code or list entry. Raises `KeyError` for other numbers |
| `TheiaMCR.printErrorListToLog()` | Log all errors in the list |
| `TheiaMCR.clearErrorList()` | Clear the list |

The module uses `saveError()`, `module()` and `errLine()` to fill the list.

## Other names

| Name | Description |
|---|---|
| `TheiaMCR.MCR_REVISION` | Module version, e.g. `'v.3.5.3'` |
| `TheiaMCR.log` | The module's logger ([Logging](../guides/logging.md)) |
| `TheiaMCR.rotatingLogFiles` | The log file handler class. `MCRControl` creates and closes it |
| `MCRInitFailed` | Stands in for a motor or `MCRBoard` that isn't initialized. Every function returns `ERR_NOT_INIT` |
| `unhandledException()` | Installed as `sys.excepthook` ([Unhandled exceptions](../guides/logging.md#unhandled-exceptions)) |

### Deprecated functions

These log a warning or error. Don't use them in new programs.

| Deprecated | Use |
|---|---|
| `MCR.IRCState(state)` | `MCR.IRC.state(state)` |
| `MCR.MCRBoard.MCRReadMotorSetup(id)` | `MCR.focus.readMotorSetup()` etc. |
| `MCR.MCRBoard.MCRWriteMotorSetup(id, ...)` | `MCR.focus.writeMotorSetup(...)` etc. |
| `MCR.MCRBoard.MCRRegardLimits(id, state)` | `MCR.focus.setRespectLimits(state)` etc. |
| `MCR.MCRBoard.MCRMotorInit(...)` | `MCR.focusInit(...)` etc. |
| `MCR.MCRBoard.MCRMove(...)` | `MCR.focus.moveRel(...)` etc. (`MCRMove` does nothing) |
