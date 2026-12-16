# Board information

Read the board serial number and firmware revision, for example to record which board is in which camera:

```python
fw = MCR.MCRBoard.readFWRevision()    # e.g. '5.3.1.0.0'
sn = MCR.MCRBoard.readBoardSN()       # e.g. '055-001234'
if fw and sn:
    print(f'Firmware {fw}, serial number {sn}')
else:
    print('Board did not reply')
```

Both return an empty string if the board doesn't reply correctly. If the board never initialized (`MCR.boardInitialized` is `False`), they return the number `-24` (`ERR_NOT_INIT`) instead, so check `boardInitialized` first.

**Firmware revision format:** each part is a hexadecimal number, so revision 5.10.1 is `'5.a.1.0.0'`. The module needs firmware 5.x or later.

**Module version:** `TheiaMCR.MCR_REVISION`, e.g. `'v.3.5.3'`. It is also logged at INFO level when a board is opened.

```python
import TheiaMCR

print('TheiaMCR', TheiaMCR.MCR_REVISION)
```
