# TheiaMCR

Python module for the Theia Technologies **MCR series motor control boards** (MCR IQ 400, 500 and 600). It drives the focus, zoom, iris and IR-cut filter motors of Theia motorized lenses over a USB virtual COM port.

```
pip install TheiaMCR
```

## Documentation

The documentation is in the repository's [`docs/` folder](https://github.com/cliquot22/TheiaMCR/blob/main/docs/README.md), kept with the code and versioned with each release.

| Task | Guide |
|---|---|
| Install and write a first program | [Getting started](https://github.com/cliquot22/TheiaMCR/blob/main/docs/getting-started.md) |
| Connect to the board and initialize (home) the motors | [Connect and initialize](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/connect-and-initialize.md) |
| Move focus, zoom and iris | [Move the motors](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/move-motors.md) |
| Switch the IR-cut filter | [Switch the IR filter](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/ir-filter.md) |
| Turn logging on or off | [Logging](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/logging.md) |
| Read the serial number and firmware revision | [Board information](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/board-information.md) |
| Change speeds, the PI limit or the setup stored on the board | [Motor settings](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/motor-settings.md) |
| Fix a problem | [Troubleshooting](https://github.com/cliquot22/TheiaMCR/blob/main/docs/guides/troubleshooting.md) |

Reference: [Python API](https://github.com/cliquot22/TheiaMCR/blob/main/docs/reference/python-api.md) · [Error codes](https://github.com/cliquot22/TheiaMCR/blob/main/docs/reference/python-api.md#error-codes) · [Lens parameters](https://github.com/cliquot22/TheiaMCR/blob/main/docs/lens-parameters.md)

## C and C++

Use the [TheiaMCR_C library](https://github.com/cliquot22/TheiaMCR_C).
