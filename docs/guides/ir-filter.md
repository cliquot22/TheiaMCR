# Switch the IR filter

The IR-cut filter (IRC) switches between a visible-light (IR-cut) filter for daytime and a clear filter for night or IR illumination.

```python
MCR.IRCInit()        # once, after opening the board

MCR.IRC.state(1)     # day: visible (IR-cut) filter
MCR.IRC.state(2)     # night: clear filter
```

| `state` | Filter |
|---|---|
| `1` | Visible (IR-cut) filter |
| `2` | Clear filter (full spectrum) |

Some lens models have other filters in these positions. See the lens specification.

`state()` returns the new state (`1` or `2`), or a negative [error code](../reference/python-api.md#error-codes) if the IRC isn't initialized, the value isn't 1 or 2, or the move failed:

```python
if MCR.IRC.state(2) != 2:
    print('IR filter switch failed')
```

The IRC is a DC motor driven for 50 ms in one direction or the other. It has no step position, so `home()`, `moveAbs()` and `moveRel()` return `ERR_NOT_SUPPORTED` for it. The board can't report which filter is in place, so set the state after initializing.
