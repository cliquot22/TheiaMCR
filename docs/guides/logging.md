# Logging

The module logs with Python's `logging` library to its own logger, `TheiaMCR.log`. It doesn't add handlers to your program's loggers or to the root logger.

| Output | Details |
|---|---|
| Console | INFO level and higher |
| Log files | On by default, DEBUG level and higher. Two files, `logA-<port>.txt` and `logB-<port>.txt`, used in turn, with up to 10000 lines each |

| OS | Log file folder |
|---|---|
| Windows | `%LOCALAPPDATA%\TheiaMCR\log` |
| Linux | `~/.local/share/TheiaMCR/log` |

## Turn logging on or off

| Want to... | Do this |
|---|---|
| No log files | `MCR = TheiaMCR.MCRControl('COM4', logFiles=False)` |
| More detail in the console | `MCR = TheiaMCR.MCRControl('COM4', moduleDebugLevel=True)` |
| Every command and reply byte | `MCR = TheiaMCR.MCRControl('COM4', communicationDebugLevel=True)` |
| Stop writing the log files, keep the console | `MCR.closeLogFiles()` |
| Change the level later | `TheiaMCR.log.setLevel(logging.WARNING)` |
| All output off | See below |

```python
import logging
import TheiaMCR

MCR = TheiaMCR.MCRControl('COM4')
TheiaMCR.log.setLevel(logging.WARNING)      # console and files: warnings and errors only
MCR.closeLogFiles()                         # stop writing the files
MCR.close()
```

Set the level **after** creating `MCRControl`, because opening log files sets it to DEBUG. The level applies to all boards in the program.

> [!IMPORTANT]
> With `logFiles=False` the module doesn't set its logger level, so your root logger's level applies. This is WARNING unless you changed it. To see INFO or DEBUG messages, or to use `moduleDebugLevel` or `communicationDebugLevel`, also set the level yourself:

```python
import logging
import TheiaMCR

TheiaMCR.log.setLevel(logging.DEBUG)
MCR = TheiaMCR.MCRControl('COM4', communicationDebugLevel=True, logFiles=False)
MCR.close()
```

### All output off

```python
import logging
import TheiaMCR

off = logging.CRITICAL + 1
TheiaMCR.log.setLevel(off)
logging.getLogger('TheiaMCR.errList').setLevel(off)     # the error list has its own logger
MCR = TheiaMCR.MCRControl('COM4', logFiles=False)
MCR.close()
```

## Log levels

| Level | Shows |
|---|---|
| ERROR | Failed moves, lost connection |
| WARNING | Rejected or limited inputs, retries |
| INFO | Port opened and closed, module version, firmware revision |
| DEBUG | Every move and its result. Also every command and reply with `communicationDebugLevel=True` |

## Add your own output

Add a handler to the module's logger:

```python
import logging
import TheiaMCR

MCR = TheiaMCR.MCRControl('COM4')

handler = logging.StreamHandler()           # or logging.FileHandler('my_app.log')
handler.setLevel(logging.WARNING)
TheiaMCR.log.addHandler(handler)            # after MCRControl()
# ...
TheiaMCR.log.removeHandler(handler)
MCR.close()
```

Add it after creating `MCRControl`, which replaces any `StreamHandler` on this logger with its own console handler. It also sets `propagate` to `False`, so these messages don't reach your root logger. If you called `logging.basicConfig()` first, the console handler uses your format.

## Error list

Every error is also added to a list in memory:

```python
import TheiaMCR

for error in TheiaMCR.errList.finalError:
    print(TheiaMCR.decipher(error))
TheiaMCR.printErrorListToLog()
TheiaMCR.clearErrorList()       # the list grows until it is cleared
```

Read the list as `TheiaMCR.errList.finalError`. The copy `TheiaMCR.finalError` is out of date after `clearErrorList()`.

Messages from the error list and from the log file handler use the loggers `TheiaMCR.errList` and `TheiaMCR.rotatingLogFiles`, which pass them on to your root logger.

## Unhandled exceptions

Importing TheiaMCR sets `sys.excepthook`, so that an unhandled exception anywhere in your program is logged. If no logging output is set up, the normal traceback is printed. If your program sets `sys.excepthook` too, do it after the import and call the previous hook.

## If the log files can't be created

An error is logged and the module carries on without the files.

## Privacy

Messages at INFO level and above don't contain the user name or local paths. The log file path is only logged at DEBUG level.
