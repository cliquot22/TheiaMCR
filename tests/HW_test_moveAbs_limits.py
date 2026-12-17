"""
Hardware test for GitHub issue #5 (PR #15): moveAbs() with the PI limit on and off, on a TL1250 lens (focus motor).

TL1250 focus: home (the PI position) is step 7959, near the high end of the range (0 - 8390).  Steps 7960 - 8390 are
past home.  moveAbs() always goes to home first and then to the target step.

What the lens should do (watch the focus motor):
    Start   focusInit() homes the motor: the lens moves to home (7959).
            moveRel(-1000): the lens moves 1000 steps away from home, to 6959.
    1.      PI limit on (default), moveAbs(4000):
            the lens moves to home (6959 -> 7959), then to 4000.
    2.      PI limit off (setRespectLimits(False)), moveAbs(4000):
            the limit is turned on for the move; the lens moves to home (4000 -> 7959), then to 4000.
            This is the issue #5 case: before the fix the lens did not stop at home and the move timed out (-62).
    3.      PI limit off, moveAbs(8100), past home:
            the lens moves to home (4000 -> 7959) and stops there; the limit is turned off; then the lens moves
            141 steps past home to 8100 (toward the end of the range).
    4.      PI limit off, moveAbs(4000), from past home:
            the lens first moves 341 steps back through home (8100 -> 7759, 200 steps margin); the limit is turned on;
            the lens moves to home (7759 -> 7959), then to 4000.
    5.      PI limit on again (setRespectLimits(True)), moveAbs(4000):
            the lens moves to home (4000 -> 7959), then to 4000.
    End     home(): the lens moves to home (4000 -> 7959).

Each move should print OK and take a few seconds; a move that times out prints FAILED (-62) after several seconds.
With SHOW_COMMANDS = True every command and reply is logged; the 0x63 setup command before each 0x73 move should
have the PI stop flag on.

Run from the project folder with the board connected (set PORT below):
    python tests/HW_test_moveAbs_limits.py

This needs a real board and moves the lens, so it is a hardware test, not a unit test: the file name starts with
HW_ so run_all_tests.py, unittest discovery and pytest don't run it.
"""

import os
import sys
import time

# use the TheiaMCR code in this project (the checked-out branch), not an installed copy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import TheiaMCR
import TheiaMCR.errList as err

PORT = 'COM7'
SHOW_COMMANDS = True       # True: log every command sent to the board and its reply (DEBUG level, very detailed)

# TL1250 (-N) focus motor (see README "Motor limits"): the PI is at the high end, so steps 7960-8390 are past the PI
FOCUS_STEPS, FOCUS_PI = 8390, 7959
NEAR_TARGET = 4000          # a normal target, on the near side of the PI
PAST_TARGET = 8100          # past the PI, below the end of the range


def move(description, target):
    """Move the focus motor with moveAbs() and print the result, the time and the step count."""
    start = time.monotonic()
    result = MCR.focus.moveAbs(target)
    elapsed = time.monotonic() - start
    status = 'OK' if result == err.ERR_OK else f'FAILED ({result}: {err.decipher(result)})'
    print(f'{description:<48} moveAbs({target}) -> {status:<10} {elapsed:5.1f} s   '
          f'currentStep {MCR.focus.currentStep}   respectLimits {MCR.focus.respectLimits}')
    return result == err.ERR_OK


MCR = TheiaMCR.MCRControl(PORT, communicationDebugLevel=SHOW_COMMANDS, logFiles=False)
try:
    if not MCR.boardInitialized:
        sys.exit(f'MCR board on {PORT} did not initialize (check the port and the USB cable)')
    print(f'TheiaMCR {TheiaMCR.MCR_REVISION} on {PORT}: homing the focus motor...')
    if not MCR.focusInit(FOCUS_STEPS, FOCUS_PI):            # homes to the PI (the lens moves)
        sys.exit('focus motor initialization failed')
    print(f'focus homed: currentStep {MCR.focus.currentStep}\n')
    MCR.focus.moveRel(-1000)  # move away from the PI to a normal position for the first test

    results = [
        move('1. PI limit on (default)', NEAR_TARGET),
    ]
    MCR.focus.setRespectLimits(False)
    results += [
        move('2. PI limit off (the issue #5 case)', NEAR_TARGET),
        move('3. PI limit off, past the PI', PAST_TARGET),
        move('4. PI limit off, from past the PI back', NEAR_TARGET),
    ]
    MCR.focus.setRespectLimits(True)
    results += [
        move('5. PI limit on again', NEAR_TARGET),
    ]
    print(f'\nhome() -> {MCR.focus.home()}   currentStep {MCR.focus.currentStep}')

    print(f'\n{"All moves OK" if all(results) else "SOME MOVES FAILED"}: {sum(results)} of {len(results)}')
    if err.finalError:
        print('Errors saved during the test:')
        err.printErrorListToLog()
finally:
    MCR.close()
