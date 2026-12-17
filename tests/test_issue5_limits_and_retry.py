"""
Tests for GitHub issue #5: moveAbs() after setRespectLimits(False), and the move retry after the port is reopened.

1. setRespectLimits(False) turns the PI stop off on the board (0x63 with both stop flags 0).  moveAbs() uses firmware
   command 0x73, which homes on the PI, so the PI stop must be on when 0x73 is sent (home() already does this).
   The simulated board doesn't model the PI, so these tests check the order of the commands sent instead: the last
   0x63 setup command for the motor before each 0x73 must have the PI stop flag set.
2. When a move fails, _motorMoveCommand() checks communication and retries the move once.  If the port had to be
   reopened, the retry was skipped although the log said "re-established".  Only absolute moves (0x73) are retried: a
   relative move may have run although its reply was lost, so it is not sent twice.
3. The default homingSpeed=-1 logs "Requested speed (-1) is outside range" on every motor init.

Problems 1 and 2 are fixed.  The test marked @unittest.expectedFailure shows the point that is still open (3).  Remove
the marker when it is fixed: an unexpected success makes the test run fail as a reminder.
"""

import logging
import unittest
from unittest.mock import patch

import serial

from mock_mcr_board import FakeMCRBoard, createMCR, closeMCR, mcr
import TheiaMCR.errList as err

FOCUS_STEPS, FOCUS_PI = 8390, 7959          # TL1250 focus: the PI is on the high side (PISide 1, left stop flag)
ERROR_REPLY = bytes([0x74, 0x01, 0x0D])
SETUP, HOME_MOVE = 0x63, 0x73
FOCUS_ID = mcr.TheiaMCR.MCR_FOCUS_MOTOR_ID


class ScriptedBoard(FakeMCRBoard):
    """Simulated board that gives the scripted replies first, e.g. {0x73: [error reply]}, then replies normally."""
    def __init__(self, script=None):
        super().__init__()
        self.script = {code: list(replies) for code, replies in (script or {}).items()}

    def _reply(self, cmd):
        replies = self.script.get(cmd[0])
        if replies:
            return replies.pop(0)
        return super()._reply(cmd)


def stopFlagsBefore(written, index, motorID):
    """Return the (left, right) PI stop flags of the last 0x63 setup command for the motor before written[index]."""
    for cmd in reversed(written[:index]):
        if cmd[0] == SETUP and cmd[1] == motorID:
            return cmd[3], cmd[4]
    return None


def commandIndexes(written, code, motorID):
    return [i for i, cmd in enumerate(written) if cmd[0] == code and cmd[1] == motorID]


class TestRespectLimitsAndHomeMove(unittest.TestCase):
    """Issue #5 problem 1: the PI stop must be on whenever 0x73 (move by way of the PI) is sent."""

    def setUp(self):
        self.MCR, self.board = createMCR()
        self.assertTrue(self.MCR.focusInit(FOCUS_STEPS, FOCUS_PI, move=False))
        # the command log is kept (it holds the setup commands); only 0x73 moves sent after `start` are checked
        self.start = len(self.board.written)

    def tearDown(self):
        closeMCR(self.MCR)
        err.clearErrorList()

    def assertPIStopOnFor0x73(self):
        moves = [i for i in commandIndexes(self.board.written, HOME_MOVE, FOCUS_ID) if i >= self.start]
        self.assertTrue(moves, 'no 0x73 command was sent')
        for index in moves:
            flags = stopFlagsBefore(self.board.written, index, FOCUS_ID)
            self.assertIsNotNone(flags, 'no 0x63 setup command before 0x73')
            self.assertTrue(any(flags), f'0x73 sent with the PI stop off (stop flags {flags})')

    def test_home_turns_PI_stop_on(self):
        # home() already turns the limits on for 0x73 and back off afterwards (regression check)
        self.MCR.focus.setRespectLimits(False)
        self.assertEqual(self.MCR.focus.home(), err.ERR_OK)
        self.assertPIStopOnFor0x73()
        self.assertFalse(self.MCR.focus.respectLimits)

    def test_moveAbs_turns_PI_stop_on_after_setRespectLimits_False(self):
        self.MCR.focus.setRespectLimits(False)
        self.assertEqual(self.MCR.focus.moveAbs(1000), err.ERR_OK)
        self.assertPIStopOnFor0x73()

    def test_moveAbs_past_PI_turns_stop_on_then_off(self):
        # target past the PI: 0x73 needs the stop on, and the move past the PI needs it off again
        self.MCR.focus.setRespectLimits(False)
        self.assertEqual(self.MCR.focus.moveAbs(FOCUS_PI + 200), err.ERR_OK)
        self.assertPIStopOnFor0x73()
        written = self.board.written
        lastHomeMove = commandIndexes(written, HOME_MOVE, FOCUS_ID)[-1]
        laterMoves = [i for i in range(lastHomeMove + 1, len(written)) if written[i][0] in (0x62, 0x66) and written[i][1] == FOCUS_ID]
        self.assertTrue(laterMoves, 'no move past the PI after 0x73')
        self.assertEqual(stopFlagsBefore(written, laterMoves[0], FOCUS_ID), (0, 0), 'PI stop not turned off for the move past the PI')
        self.assertFalse(self.MCR.focus.respectLimits)

    def test_moveAbs_with_limits_on(self):
        # the normal case (regression check)
        self.assertEqual(self.MCR.focus.moveAbs(1000), err.ERR_OK)
        self.assertPIStopOnFor0x73()

    def test_motor_init_turns_PI_stop_on_again(self):
        # a reused connection: initializing (and homing) the motor again after setRespectLimits(False)
        self.MCR.focus.setRespectLimits(False)
        self.assertTrue(self.MCR.focusInit(FOCUS_STEPS, FOCUS_PI, move=True))
        self.assertTrue(self.MCR.focus.respectLimits)
        self.assertPIStopOnFor0x73()


class TestMoveRetryAfterPortReopened(unittest.TestCase):
    """Issue #5 problem 2: a failed move is retried once after communication is re-established."""

    def tearDown(self):
        closeMCR(self.MCR)
        err.clearErrorList()

    def moveAbsWithFailures(self, script):
        self.MCR, _ = createMCR()
        self.assertTrue(self.MCR.focusInit(FOCUS_STEPS, FOCUS_PI, move=False))
        board = ScriptedBoard(script)
        self.MCR.serialPort = board              # switch to the scripted board after initialization
        self.MCR.com.serialPort = board
        with patch('serial.Serial', new=lambda *args, **kwargs: board):   # used if the port is reopened
            result = self.MCR.focus.moveAbs(1000)
        return result, board

    def test_retry_when_board_still_answers(self):
        # the move fails once, the firmware check succeeds: the move is sent again and succeeds (regression check)
        result, board = self.moveAbsWithFailures({HOME_MOVE: [ERROR_REPLY]})
        self.assertEqual(len(commandIndexes(board.written, HOME_MOVE, FOCUS_ID)), 2)
        self.assertEqual(result, err.ERR_OK)
        self.assertEqual(self.MCR.focus.currentStep, 1000)
        self.assertEqual(self.MCR.boardCommunicationRestarts, 0)

    def test_retry_after_port_reopened(self):
        # the move fails, the firmware check fails so the port is reopened ("re-established"): the move must be retried
        result, board = self.moveAbsWithFailures({HOME_MOVE: [ERROR_REPLY], 0x76: [ERROR_REPLY]})
        self.assertEqual(self.MCR.boardCommunicationRestarts, 1, 'the port was not reopened')
        self.assertEqual(len(commandIndexes(board.written, HOME_MOVE, FOCUS_ID)), 2, 'the move was not retried')
        self.assertEqual(result, err.ERR_OK)
        self.assertEqual(self.MCR.focus.currentStep, 1000)

    def test_relative_move_not_repeated(self):
        # a relative move (0x62, 0x66) may have run although its reply was lost: it is not sent again, the step count is not
        # changed and the move returns an error, also when communication works
        self.MCR, _ = createMCR()
        self.assertTrue(self.MCR.focusInit(FOCUS_STEPS, FOCUS_PI, move=False))
        board = ScriptedBoard({0x66: [ERROR_REPLY]})
        self.MCR.serialPort = board
        with patch('serial.Serial', new=lambda *args, **kwargs: board):
            result = self.MCR.focus.moveRel(100, correctForBL=False)
        self.assertEqual(len([c for c in board.written if c[0] in (0x62, 0x66)]), 1, 'the relative move was sent again')
        self.assertIn(bytes([0x76, 0x0D]), board.written, 'communication was not checked')
        self.assertEqual(result, err.ERR_BAD_MOVE)
        self.assertEqual(self.MCR.focus.currentStep, 0)

    def test_no_retry_when_communication_fails(self):
        # the move fails and the port can't be reopened: no retry, error returned, step unchanged
        self.MCR, _ = createMCR()
        self.assertTrue(self.MCR.focusInit(FOCUS_STEPS, FOCUS_PI, move=False))
        board = ScriptedBoard({HOME_MOVE: [ERROR_REPLY], 0x76: [ERROR_REPLY]})
        self.MCR.serialPort = board
        with patch('serial.Serial', side_effect=serial.SerialException('could not open port')):
            result = self.MCR.focus.moveAbs(1000)
        self.assertEqual(len(commandIndexes(board.written, HOME_MOVE, FOCUS_ID)), 1)
        self.assertEqual(result, err.ERR_BAD_MOVE)
        self.assertEqual(self.MCR.focus.currentStep, 0)


class TestDefaultHomingSpeed(unittest.TestCase):
    """Issue #5 minor point: the default homingSpeed (-1, meaning 'use the default speed') should not log a warning."""

    def tearDown(self):
        closeMCR(self.MCR)

    @unittest.expectedFailure   # issue #5: "Requested speed (-1) is outside range" is logged on every motor init
    def test_default_homing_speed_logs_no_warning(self):
        self.MCR, _ = createMCR()
        records = []
        collector = logging.Handler(logging.WARNING)
        collector.emit = records.append
        logger = logging.getLogger(mcr.TheiaMCR.MCRControl.log.name)
        logger.addHandler(collector)
        try:
            self.MCR.focusInit(FOCUS_STEPS, FOCUS_PI, move=False)
            self.MCR.irisInit(75, move=False)
        finally:
            logger.removeHandler(collector)
        self.assertEqual([r.getMessage() for r in records if 'outside range' in r.getMessage()], [])
        self.assertEqual(self.MCR.focus.homingSpeed, mcr.TheiaMCR.MCR_FZ_HOME_SPEED)


if __name__ == '__main__':
    unittest.main(verbosity=2)
