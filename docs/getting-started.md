# Getting started

This page takes you from installation to a moving lens.

## 1. Install

```bash
pip install TheiaMCR
```

You need Python 3.10 or later, on Windows or Linux. `pyserial` is installed automatically.

## 2. Connect the board and find the serial port

Connect the lens to the MCR board, and the board to the computer by USB. The board appears as a serial port:

| OS | Typical name | How to find it |
|---|---|---|
| Windows | `COM3`, `COM4`, ... | Device Manager → **Ports (COM & LPT)** |
| Linux | `/dev/ttyUSB0`, `/dev/ttyACM0` | `ls /dev/ttyUSB* /dev/ttyACM*` after plugging in the board |

On either system, `python -m serial.tools.list_ports -v` lists the ports.

> [!NOTE]
> On Linux, your user needs access to the port. Add it to the `dialout` group (`sudo usermod -aG dialout $USER`), then log out and back in.

## 3. First program

```python
import TheiaMCR

MCR = TheiaMCR.MCRControl('COM4')           # '/dev/ttyUSB0' on Linux
if not MCR.boardInitialized:
    MCR.close()
    raise SystemExit('No MCR board found. Check the port and the USB cable.')

print('Firmware', MCR.MCRBoard.readFWRevision(), 'board', MCR.MCRBoard.readBoardSN())

# Initialize the motors (TL1250 lens). Focus, zoom and iris move to their home positions.
MCR.focusInit(steps=8390, pi=7959)
MCR.zoomInit(steps=3227, pi=3119)
MCR.irisInit(steps=75)
MCR.IRCInit()

MCR.focus.moveAbs(4000)      # focus to step 4000
MCR.zoom.moveRel(-500)       # zoom 500 steps toward tele
MCR.iris.moveAbs(40)         # iris to step 40 (0 is open)
MCR.IRC.state(1)             # visible (IR-cut) filter

print('Focus at step', MCR.focus.currentStep)
MCR.close()
```

Each move waits until the board reports that it is done, so you don't need delays between moves. For your lens's numbers, see [Lens parameters](lens-parameters.md).

> [!NOTE]
> The log shows `Requested speed (-1) is outside range` when a motor is initialized without a `homingSpeed`. This is harmless: the default speed is used.

## Next steps

- [Connect and initialize](guides/connect-and-initialize.md)
- [Move the motors](guides/move-motors.md)
- [All guides](README.md#guides-by-task)
