"""
moveRel() backlash correction for a PI at either end of the range, and the maximum length of the error list.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mock_mcr_board import closeMCR, createMCR
import TheiaMCR.errList as err


class TestBacklashCorrection(unittest.TestCase):
    def setUp(self):
        self.MCR, self.board = createMCR()
        self.addCleanup(closeMCR, self.MCR)
        # TL410 lens: the focus PI is at the high end and the zoom PI is at the low end
        self.MCR.focusInit(9353, 8652)
        self.MCR.zoomInit(4073, 154)
        self.MCR.irisInit(75)

    def moves(self, motor, start, steps, **kwargs):
        """Call moveRel from the start step and return the relative moves sent to the board (+ is toward maxSteps)."""
        motor.currentStep = start
        self.board.clear()
        self.assertEqual(motor.moveRel(steps, **kwargs), err.ERR_OK)
        self.assertEqual(motor.currentStep, start + steps)
        return [int.from_bytes(c[2:4], 'big') * (1 if c[0] == 0x66 else -1) for c in self.board.motionCommands()]

    def test_toward_PI(self):
        self.assertEqual(self.moves(self.MCR.focus, 4000, 500), [560, -60])
        self.assertEqual(self.moves(self.MCR.zoom, 2000, -500), [-560, 60])

    def test_away_from_PI(self):
        self.assertEqual(self.moves(self.MCR.focus, 4000, -500), [-500])
        self.assertEqual(self.moves(self.MCR.zoom, 2000, 500), [500])

    def test_correction_stops_at_PI(self):
        self.assertEqual(self.moves(self.MCR.focus, 8132, 500), [520, -20])
        self.assertEqual(self.moves(self.MCR.zoom, 674, -500), [-520, 20])
        # move to the PI: no room for a correction
        self.assertEqual(self.moves(self.MCR.focus, 8152, 500), [500])
        self.assertEqual(self.moves(self.MCR.zoom, 654, -500), [-500])

    def test_limit_off_correction_stops_at_end_of_range(self):
        self.MCR.focus.respectLimits = self.MCR.zoom.respectLimits = False
        self.assertEqual(self.moves(self.MCR.focus, 8653, 680), [700, -20])
        self.assertEqual(self.moves(self.MCR.zoom, 200, -180), [-200, 20])
        # past the end of the range: no correction
        self.assertEqual(self.moves(self.MCR.focus, 9000, 400), [400])
        self.assertEqual(self.moves(self.MCR.zoom, 100, -150), [-150])

    def test_correction_off(self):
        self.assertEqual(self.moves(self.MCR.zoom, 2000, -500, correctForBL=False), [-500])

    def test_iris_not_corrected(self):
        for respectLimits in (True, False):
            self.MCR.iris.respectLimits = respectLimits
            # 0x66 opens the iris (toward step 0)
            self.assertEqual(self.moves(self.MCR.iris, 60, -20), [20])


class TestErrorListLength(unittest.TestCase):
    def setUp(self):
        err.clearErrorList()
        self.addCleanup(err.clearErrorList)

    def test_keeps_last_100(self):
        for line in range(250):
            err.saveError(err.ERR_RANGE, err.MOD_MCR, line)
        self.assertEqual([e[2] for e in err.finalError], list(range(150, 250)))

    def test_same_list_until_cleared(self):
        errors = err.finalError
        for line in range(101):
            err.saveError(err.ERR_RANGE, err.MOD_MCR, line)
        self.assertIs(err.finalError, errors)


if __name__ == '__main__':
    unittest.main()
