"""
Byte-level stand-in for the MCR board serial port used by the unit tests.
The module code (readFWRevision, _sendCmd, response parsing) runs unchanged; only the serial port is replaced.
Every command written to the port is recorded so tests can check exactly what would be sent to the board.
"""

import itertools
import os
import sys
from unittest.mock import patch

import serial

# make the TheiaMCR package in this repository importable when the tests are run from any folder
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import TheiaMCR as mcr

# firmware commands that move a motor (see the motor control documentation)
MOTION_COMMANDS = {0x62, 0x66, 0x73}
FW_REVISION_CMD = bytes([0x76, 0x0D])
FW_REVISION_REPLY = bytes([0x76, 0x05, 0x01, 0x02, 0x03, 0x04, 0x0D])    # firmware 5.1.2.3.4

_portNumbers = itertools.count(1)


class FakeMCRBoard:
    """Replaces serial.Serial.  Replies to each command the way a working MCR board would."""

    def __init__(self, fwReply=FW_REVISION_REPLY):
        self.fwReply = fwReply          # None: the board does not reply to the firmware version request
        self.written = []               # every command written, as bytes
        self._pending = b''
        self.setups = {}                # motor setup written with 0x63, by motor ID (returned by 0x67)
        self.is_open = True
        self.connected = True           # False: the USB cable is unplugged, port access raises SerialException
        self.unplugAfterNextWrite = False   # True: the cable is unplugged after the next command is written (mid-command)

    # serial.Serial interface used by TheiaMCR
    @property
    def in_waiting(self):
        self._checkConnected()
        return len(self._pending)

    def write(self, data):
        self._checkConnected()
        cmd = bytes(data)
        self.written.append(cmd)
        self._pending = self._reply(cmd)
        if self.unplugAfterNextWrite:
            self.unplug()
        return len(cmd)

    def read(self, size=1):
        # like pyserial: up to size bytes; the rest stays in the buffer
        self._checkConnected()
        reply, self._pending = self._pending[:size], self._pending[size:]
        return reply

    def read_until(self, expected=b'\n', size=None):
        # like pyserial: up to and including the first expected byte(s)
        self._checkConnected()
        end = self._pending.find(expected)
        n = len(self._pending) if end < 0 else end + len(expected)
        if size is not None:
            n = min(n, size)
        return self.read(n)

    def readline(self):
        # like pyserial: stops at the first 0x0A byte, even inside the data
        return self.read_until(b'\n')

    def flush(self): pass
    def reset_input_buffer(self): self._pending = b''
    def reset_output_buffer(self): pass
    def close(self): self.is_open = False

    def _reply(self, cmd):
        code = cmd[0]
        if code == 0x76:
            return self.fwReply or b''
        if code == 0x63 and len(cmd) == 12:
            self.setups[cmd[1]] = cmd[2:11]     # type, stops, max steps, min speed, max speed
            return bytes([code, 0x00, 0x0D])
        if code == 0x67:
            # read motor setup: what 0x63 wrote for this motor, otherwise stepper, wide/far stop, max steps 8390,
            # speeds 100-1500.  The iris and IRC setups have a minimum speed of 10 (a 0x0A data byte), as on the real board
            stored = self.setups.get(cmd[1], bytes([0x00, 0x01, 0x00, 0x20, 0xC6, 0x00, 0x64, 0x05, 0xDC]))
            return bytes([0x67, cmd[1]]) + bytes(stored) + bytes([0x0D])
        if code == 0x79:
            return bytes([0x79, 0x05, 0x50, 0x00, 0x00, 0x80, 0x95, 0x0D])
        if code == 0x6B:
            return b''                  # set communication path has no reply
        if code in MOTION_COMMANDS:
            return bytes([0x74, 0x00, 0x0D])    # the real board (FW 5.3.1) replies 0x74 0x00 0x0D when a move is done
        return bytes([code, 0x00, 0x0D])

    def _checkConnected(self):
        if not self.connected:
            raise serial.SerialException('device disconnected')

    # helpers for the tests
    def unplug(self):
        self.connected = False
        self.unplugAfterNextWrite = False
        self._pending = b''

    def plugIn(self):
        self.connected = True
        self.is_open = True

    def motionCommands(self):
        return [c for c in self.written if c and c[0] in MOTION_COMMANDS]

    def clear(self):
        self.written.clear()


def createMCR(board=None):
    """
    Create an MCRControl instance connected to a FakeMCRBoard on a unique port name (MCRControl keeps one instance per port).
    ### return: [MCRControl instance, FakeMCRBoard]
    """
    board = board or FakeMCRBoard()
    with patch('serial.Serial', return_value=board):
        MCR = mcr.MCRControl(f'COM_FAKE{next(_portNumbers)}', logFiles=False)
    return MCR, board


def closeMCR(MCR):
    """Close the instance and remove it from the MCRControl port cache."""
    try:
        MCR.close()
    except Exception:
        pass
    mcr.MCRControl._instances.pop(getattr(MCR, 'serialPortName', None), None)
