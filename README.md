# TheiaMCR

Python module for the [Theia Technologies](https://www.theiatech.com) **[MCR series motor control boards](https://www.theiatech.com/lenses/accessories/mcr/)** (MCR IQ 400, 500 and 600). It drives the focus, zoom, iris and IR-cut filter (IRC) motors of Theia motorized lenses over a USB virtual COM port.

```bash
pip install TheiaMCR
```

```python
import TheiaMCR

MCR = TheiaMCR.MCRControl('COM4')       # open the board ('/dev/ttyUSB0' on Linux)
if MCR.boardInitialized:
    MCR.focusInit(steps=8390, pi=7959)  # TL1250 lens: steps, PI position (moves to home)
    MCR.focus.moveAbs(4000)             # move focus to step 4000
MCR.close()
```

Requires Python 3.10 or later, on Windows or Linux.

## Documentation

**[docs/](https://github.com/cliquot22/TheiaMCR/blob/main/docs/README.md)**: getting started, guides by task, and the API reference.

| | |
|---|---|
| [Getting started](https://github.com/cliquot22/TheiaMCR/blob/main/docs/getting-started.md) | Install, find the serial port, first program |
| [Connect and initialize](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/connect-and-initialize.md) | Open the board, home the motors |
| [Move the motors](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/move-motors.md) | Absolute and relative moves |
| [Switch the IR filter](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/ir-filter.md) | Day/night filter |
| [Logging](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/logging.md) | Log levels, log files, error list |
| [Board information](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/board-information.md) | Serial number and firmware revision |
| [Motor settings](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/motor-settings.md) | Speeds, PI limit, setup stored on the board |
| [Troubleshooting](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/troubleshooting.md) | Common problems, reconnecting |
| [Python API](https://github.com/cliquot22/TheiaMCR/blob/main/docs/reference/python-api.md) · [Lens parameters](https://github.com/cliquot22/TheiaMCR/blob/main/docs/lens-parameters.md) | Reference |

[Examples/Examples.py](https://github.com/cliquot22/TheiaMCR/blob/main/Examples/Examples.py) is a longer program with a menu of examples to run with your board.

## Good to know

- **Importing** TheiaMCR sets `sys.excepthook` so that unhandled exceptions are logged. See [Logging](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/logging.md#unhandled-exceptions).
- **Log files** are written to the user's application data folder by default. Turn them off with `MCRControl(port, logFiles=False)`.
- **Thread safety:** the module is not thread-safe. Call it from one thread, or protect all calls with your own lock. Only one program should open the board's port at a time. See [Thread safety](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/troubleshooting.md#thread-safety).

## C and C++

Use the [TheiaMCR_C library](https://github.com/cliquot22/TheiaMCR_C).

## Unit tests

The unit tests use a simulated board, so no hardware is needed. They also run the code examples in the documentation. See [tests/README_ALL_TESTS.md](https://github.com/cliquot22/TheiaMCR/blob/main/tests/README_ALL_TESTS.md).

```bash
python tests/run_all_tests.py
```

## Security

Report vulnerabilities as described in [SECURITY.md](https://github.com/cliquot22/TheiaMCR/blob/main/SECURITY.md).

## License

[BSD-3-Clause](https://github.com/cliquot22/TheiaMCR/blob/main/LICENSE). Copyright 2023-2026 Theia Technologies.

## Contact

Mark Peterson, Theia Technologies  
[mpeterson@theiatech.com](mailto:mpeterson@theiatech.com)
