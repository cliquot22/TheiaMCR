# Troubleshooting

Start by reading the log (see [Logging](logging.md)). Most problems are named there.

| Symptom | Likely cause | What to do |
|---|---|---|
| `boardInitialized` is `False`, log says *Serial port not open* | Wrong port name, or no permission | Check the port name ([Getting started](../getting-started.md#2-connect-the-board-and-find-the-serial-port)). On Linux, add your user to `dialout` |
| Log says *already in use by another application* | Another program, or an earlier `MCRControl`, has the port open | Close the other program. Call `MCR.close()` before connecting again |
| Log says *No response received from MCR controller* | Board not powered, another device on the port, or board firmware older than 5.x | Check power and the USB cable, and confirm it's the MCR's port. For a firmware update, contact Theia |
| Functions return `-24`, log says *cannot be executed because MCRBoard is not initialized* | The board or the motor isn't initialized | Check `boardInitialized`, then call `focusInit()` etc. and check the result |
| `TypeError` when unpacking `readMotorSetup()` | The motor isn't initialized, so it returned `-24` | Initialize the motor first |
| Functions return `-69`, log says *outside range* or *must be a number* | A value is out of range or the wrong type | See [Move the motors: Ranges](move-motors.md#ranges) |
| Log says *Requested speed (-1) is outside range* at initialization | No `homingSpeed` given | Harmless, the default is used |
| A move returns `-62` | The board reported a failed move or didn't reply | Check the lens cable. Call `home()` before moving again |
| The position is off after many moves | The motor hit a hard stop, or went past the PI | Call `home()`. Keep the PI limit on unless you need the full range |
| No INFO messages with `logFiles=False` | The logger level isn't set | `TheiaMCR.log.setLevel(logging.INFO)` |
| Everything fails after the USB cable was unplugged | The port was lost | See below |

## Reconnect after a USB disconnect

```python
if MCR.checkBoardCommunication() and MCR.MCRBoard.readFWRevision():
    MCR.focus.home()        # the positions are unknown after a lost connection
    MCR.zoom.home()
    MCR.iris.home()
else:
    print('Board not responding. Check the USB connection.')
```

`checkBoardCommunication()` asks the board for a reply. If there is none, it reopens the serial port and returns `True` if the port opened. It doesn't ask the board again, so the example reads the firmware revision to confirm. You can call it repeatedly until the board is back.

A failed move does the same check automatically. `MCR.boardCommunicationRestarts` counts how often the port was reopened.

## Reporting a problem

Create `MCRControl` with `communicationDebugLevel=True` and include the log files. They show every byte sent to and received from the board. Report the problem on the [issue tracker](https://github.com/cliquot22/TheiaMCR/issues), or report security problems as described in the [security policy](https://github.com/cliquot22/TheiaMCR/blob/main/SECURITY.md).

## Thread safety

The module is **not thread-safe**. Each command waits for the board's reply, and calls from several threads at the same time can mix up commands and replies. Call the module from one thread, or protect all calls with your own lock:

```python
import threading

lock = threading.Lock()

def moveFocus(step):
    with lock:
        return MCR.focus.moveAbs(step)

moveFocus(4000)
```

Only one program should open the board's port at a time. Windows blocks a second program, but Linux does not by default.
