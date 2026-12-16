"""
Homing speed: homing (motor init and home()) runs at homingSpeed, and moves after homing run at the normal motor speed.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mock_mcr_board import closeMCR, createMCR


def speeds(board):
    """The speed (pps) in each motor move command, then forget the commands."""
    result = [int.from_bytes(cmd[5:7], 'big') for cmd in board.motionCommands()]
    board.clear()
    return result


class TestHomingSpeed(unittest.TestCase):
    def setUp(self):
        self.MCR, self.board = createMCR()
        self.addCleanup(closeMCR, self.MCR)

    def test_focus_zoom_init(self):
        for name, init in (('focus', self.MCR.focusInit), ('zoom', self.MCR.zoomInit)):
            with self.subTest(motor=name):
                self.assertTrue(init(3227, 3119, homingSpeed=600))
                self.assertEqual(speeds(self.board), [600])
                getattr(self.MCR, name).moveRel(-500)
                self.assertEqual(speeds(self.board), [1200])

    def test_iris_init(self):
        self.assertTrue(self.MCR.irisInit(75, homingSpeed=50))
        self.assertEqual(speeds(self.board), [50])
        self.MCR.iris.moveRel(40)
        self.assertEqual(speeds(self.board), [100])

    def test_default_homing_speed(self):
        self.MCR.focusInit(8390, 7959)
        self.MCR.irisInit(75)
        self.assertEqual(speeds(self.board), [1200, 100])

    def test_iris_home_after_setHomingSpeed(self):
        self.MCR.irisInit(75, move=False)
        self.MCR.iris.setHomingSpeed(60)
        self.MCR.iris.home()
        self.assertEqual(speeds(self.board), [60])
        self.assertEqual(self.MCR.iris.currentStep, 0)

    def test_home_does_not_change_motor_speed(self):
        self.MCR.focusInit(8390, 7959, homingSpeed=600)
        self.MCR.focus.setMotorSpeed(900)
        self.MCR.focus.home()
        self.MCR.focus.moveRel(-500)
        self.assertEqual(speeds(self.board)[-2:], [600, 900])


if __name__ == '__main__':
    unittest.main()
