# TheiaMCR documentation

Python module for the Theia Technologies **MCR series motor control boards** (MCR IQ 400, 500 and 600). It drives the focus, zoom, iris and IR-cut filter (IRC) motors of Theia motorized lenses over a USB virtual COM port.

> [!NOTE]
> These pages describe the code in this branch. For a released version, open the `docs/` folder of that release's tag.

## Start here

- [Getting started](getting-started.md): install, find the serial port, first program

## Guides by task

| Task | Guide |
|---|---|
| Connect to the board and initialize (home) the motors | [Connect and initialize](guides/connect-and-initialize.md) |
| Move focus, zoom and iris (absolute or relative) | [Move the motors](guides/move-motors.md) |
| Switch the IR-cut filter (day/night) | [Switch the IR filter](guides/ir-filter.md) |
| Turn logging on or off, find the log files | [Logging](guides/logging.md) |
| Read the board serial number and firmware revision | [Board information](guides/board-information.md) |
| Change speeds, the PI limit, or the setup stored on the board | [Motor settings](guides/motor-settings.md) |
| Recover after a USB disconnect, fix common problems | [Troubleshooting](guides/troubleshooting.md) |

## Reference

- [Python API](reference/python-api.md): `MCRControl`, the motors, `MCRBoard` and the error codes
- [Lens parameters](lens-parameters.md): step counts and PI positions for each lens

Every public function also has a docstring, so `help(TheiaMCR.MCRControl.motor.moveRel)` works in a Python console.

For a longer program with a menu of examples, see [Examples/Examples.py](https://github.com/cliquot22/TheiaMCR/blob/main/Examples/Examples.py).

## C and C++

Use the [TheiaMCR_C library](https://github.com/cliquot22/TheiaMCR_C). Its functions are similar, but the return values and some details are different.

## Maintaining these pages

`tests/test_docs.py` runs with the unit tests and checks these pages, so an example that no longer matches the module fails the tests:

- ` ```python ` blocks that create an `MCRControl` are run as complete programs with a simulated board. Other blocks are run with `MCR` connected to a simulated board and the TL1250 motors initialized. An example fails if it raises an exception or adds an error to the error list.
- Put `<!-- signature -->` on the line before a block that only shows a function signature. Its parameters and defaults are compared with the module.
- Links between pages and to headings must work, and every public function must have a docstring that describes its parameters and an entry in the reference.

To see the pages as a website, see the comment in [mkdocs.yml](https://github.com/cliquot22/TheiaMCR/blob/main/mkdocs.yml).
