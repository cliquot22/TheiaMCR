"""
Reply length tests: _sendCmd reads each reply by its expected length (MCR_REPLY_LENGTHS).

Found with the hardware test (HW_test_full_board.py): the iris and IRC setups have a minimum speed of 10, which is a
0x0A data byte in the 12-byte 0x67 reply.  _sendCmd used readline(), which stops at 0x0A, so readMotorSetup() got
9 bytes and failed, and the last 3 bytes were left in the buffer and read as the start of the next reply.  The
simulated board's readline() stops at 0x0A like pyserial, so these tests fail with a readline() based _sendCmd.
"""

import unittest

from mock_mcr_board import FakeMCRBoard, createMCR, closeMCR, mcr
import TheiaMCR.errList as err

REPLY_LENGTHS = mcr.TheiaMCR.MCR_REPLY_LENGTHS


class TestReplyLength(unittest.TestCase):
    def setUp(self):
        self.MCR, self.board = createMCR()

    def tearDown(self):
        closeMCR(self.MCR)
        err.clearErrorList()

    def test_reply_lengths(self):
        self.assertEqual(REPLY_LENGTHS, {0x62: 3, 0x66: 3, 0x73: 3, 0x63: 3, 0x67: 12, 0x76: 7, 0x79: 8})

    def test_iris_setup_with_0x0A_byte(self):
        # the iris setup written by irisInit() has a speed range of 10-200: the minimum speed is 00 0A
        # (before v3.5.4 irisInit() wrote the IRC range 10-1000: 67 03 00 00 00 00 4b 00 0a 03 e8 0d on the real board)
        self.assertTrue(self.MCR.irisInit(75, move=False))
        self.assertEqual(self.MCR.iris.readMotorSetup(), (True, 0, False, False, 75, 10, 200, err.ERR_OK))

    def test_IRC_setup_with_0x0A_byte(self):
        # IRC: DC motor, speed range 10-1000
        self.assertTrue(self.MCR.IRCInit())
        self.assertEqual(self.MCR.IRC.readMotorSetup(), (True, 1, False, False, 1000, 10, 1000, err.ERR_OK))

    def test_setup_with_0x0D_data_byte(self):
        # max steps 269 is 01 0D: a 0x0D data byte must not end the reply
        self.assertTrue(self.MCR.focusInit(8390, 7959, move=False))
        self.board.setups[1] = bytes([0x00, 0x01, 0x00, 0x01, 0x0D, 0x00, 0x64, 0x05, 0xDC])
        self.assertEqual(self.MCR.focus.readMotorSetup(), (True, 0, True, False, 269, 100, 1500, err.ERR_OK))

    def test_firmware_part_10(self):
        # firmware 5.10.1: the 0x0A byte is part of the 7-byte reply (the parts are shown in hexadecimal)
        self.board.fwReply = bytes([0x76, 0x05, 0x0A, 0x01, 0x00, 0x00, 0x0D])
        self.assertEqual(self.MCR.MCRBoard.readFWRevision(), '5.a.1.0.0')

    def test_next_command_after_iris_setup(self):
        # the whole 0x67 reply is read, so the next command gets its own reply
        self.assertTrue(self.MCR.irisInit(75, move=False))
        self.MCR.iris.readMotorSetup()
        self.assertEqual(self.MCR.MCRBoard.readFWRevision(), '5.1.2.3.4')

    def test_old_bytes_are_discarded(self):
        # bytes left in the buffer (e.g. a late reply) are discarded before a command, not read as its reply
        self.assertTrue(self.MCR.focusInit(8390, 7959, move=False))
        self.MCR.focus.currentStep = 4000
        original = self.board.write

        def writeWithOldBytes(data):
            # the old bytes are still there when the command is written unless the module cleared them first
            stale = self.board._pending
            count = original(data)
            self.board._pending = stale + self.board._pending
            return count

        self.board.write = writeWithOldBytes
        self.board._pending = bytes([0x03, 0xE8, 0x0D])
        self.assertEqual(self.MCR.focus.moveRel(100, correctForBL=False), err.ERR_OK)
        self.assertEqual(self.MCR.focus.currentStep, 4100)

    def test_short_reply_to_setup_read(self):
        # an error reply shorter than 12 bytes is returned as it is (no hang) and readMotorSetup() fails cleanly
        self.assertTrue(self.MCR.focusInit(8390, 7959, move=False))
        original = self.board._reply
        self.board._reply = lambda cmd: bytes([0x74, 0x01, 0x0D]) if cmd[0] == 0x67 else original(cmd)
        result = self.MCR.focus.readMotorSetup()
        self.assertFalse(result[0])
        self.assertEqual(result[7], err.ERR_NO_COMMUNICATION)


if __name__ == '__main__':
    unittest.main(verbosity=2)
