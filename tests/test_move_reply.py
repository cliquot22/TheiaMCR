"""
Move reply tests: a move (0x62, 0x66, 0x73) only counts as done when the board replies exactly 74 00 0D.

The real board (firmware 5.3.1) replies 74 00 0D when a move is done.  Any other reply, including an echo of the
command byte with 00 (e.g. 66 00 0D) or a reply of the wrong length, is a failed move: the step count is not changed
and the move returns ERR_BAD_MOVE.  A failed absolute move (0x73) is retried once; a relative move is not repeated.
"""

import unittest
from unittest.mock import patch

from mock_mcr_board import FakeMCRBoard, createMCR, closeMCR, mcr
import TheiaMCR.errList as err

FOCUS_STEPS, FOCUS_PI = 8390, 7959
MOVE_DONE = bytes([0x74, 0x00, 0x0D])

# replies that must not count as a finished move
WRONG_REPLIES = {
    'command byte echoed with 00': bytes([0x66, 0x00, 0x0D]),
    'error status': bytes([0x74, 0x01, 0x0D]),
    'other status': bytes([0x74, 0x02, 0x0D]),
    'too short': bytes([0x74, 0x00]),
    'extra byte': bytes([0x74, 0x00, 0x00, 0x0D]),
    'no terminator': bytes([0x74, 0x00, 0x0A]),
}


class ScriptedBoard(FakeMCRBoard):
    """Simulated board that gives the scripted replies first, e.g. {0x66: [reply]}, then replies normally."""
    def __init__(self, script=None):
        super().__init__()
        self.script = {code: list(replies) for code, replies in (script or {}).items()}

    def _reply(self, cmd):
        replies = self.script.get(cmd[0])
        if replies:
            return replies.pop(0)
        return super()._reply(cmd)


class TestMoveReply(unittest.TestCase):
    def setUp(self):
        self.MCR, _ = createMCR()
        self.assertTrue(self.MCR.focusInit(FOCUS_STEPS, FOCUS_PI, move=False))

    def tearDown(self):
        closeMCR(self.MCR)
        err.clearErrorList()

    def useBoard(self, script):
        board = ScriptedBoard(script)
        self.MCR.serialPort = board
        return board

    def test_simulated_board_replies_move_done(self):
        # the simulated board used by all tests replies like the real board
        board = FakeMCRBoard()
        for command in (0x62, 0x66, 0x73):
            with self.subTest(command=hex(command)):
                self.assertEqual(board._reply(bytes([command, 0x01, 0x00, 0x64, 0x01, 0x04, 0xB0, 0x0D])), MOVE_DONE)

    def test_move_done_reply_is_success(self):
        self.useBoard({})
        self.assertEqual(self.MCR.focus.moveAbs(4000), err.ERR_OK)
        self.assertEqual(self.MCR.focus.moveRel(100, correctForBL=False), err.ERR_OK)
        self.assertEqual(self.MCR.focus.currentStep, 4100)

    def test_wrong_reply_fails_relative_move(self):
        for description, reply in WRONG_REPLIES.items():
            with self.subTest(reply=description):
                self.MCR.focus.currentStep = 4000
                board = self.useBoard({0x66: [reply]})
                with patch('serial.Serial', new=lambda *args, **kwargs: board):
                    result = self.MCR.focus.moveRel(100, correctForBL=False)
                self.assertEqual(result, err.ERR_BAD_MOVE)
                self.assertEqual(self.MCR.focus.currentStep, 4000)
                self.assertEqual(len([c for c in board.written if c[0] == 0x66]), 1, 'relative move repeated')

    def test_wrong_reply_to_absolute_move_is_retried(self):
        # the old echo reply (73 00 0D) is a failed move: the 0x73 move is sent once more and then succeeds
        board = self.useBoard({0x73: [bytes([0x73, 0x00, 0x0D])]})
        with patch('serial.Serial', new=lambda *args, **kwargs: board):
            result = self.MCR.focus.moveAbs(4000)
        self.assertEqual(result, err.ERR_OK)
        self.assertEqual(len([c for c in board.written if c[0] == 0x73]), 2)
        self.assertEqual(self.MCR.focus.currentStep, 4000)

    def test_move_done_constant(self):
        self.assertEqual(mcr.TheiaMCR.MCR_MOVE_DONE_REPLY, MOVE_DONE)


if __name__ == '__main__':
    unittest.main(verbosity=2)
