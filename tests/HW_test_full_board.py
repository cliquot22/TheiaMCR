"""
Extended hardware test: TheiaMCR with a real MCR board and lens, on Windows or Linux.

The unit tests use a simulated board.  This script checks what only real hardware can show: the board's real replies,
move timing and speeds, the PI limit, the IR filter, the operating system's serial port behavior, and recovery after the
USB cable is unplugged.  The lens moves.

Sections (each check prints PASS, FAIL, INFO, MANUAL or SKIP; a summary is printed at the end):
    1. Environment       OS, Python, pyserial and TheiaMCR versions; the serial ports found, with the board's USB ID.
                         Linux: read/write permission on the port (the user must be in the 'dialout' group).
    2. Connect           MCRControl() opens the port and identifies the board; a second MCRControl() for the same
                         port returns the same object.
    3. Board replies     raw replies to the firmware (76 0D) and serial number (79 0D) commands: length, first and last
                         byte, and what readFWRevision() / readBoardSN() decode from them.
    4. Second program    a second, separate open of the same port (as another program would do).  Windows refuses it
                         ('access denied'); Linux normally allows it.  The board must still reply afterwards.
    5. Motor init        focusInit(), zoomInit() and irisInit() home the motors; IRCInit().  The setup stored on the
                         board (readMotorSetup) must match the lens values.
    6. Moves             for focus and zoom: moveRel() away from the PI, moveRel() toward the PI (backlash
                         correction), moveAbs() to the middle of the range and near the PI, moveRel() past the PI with
                         the limit on (must stop at the PI), moveAbs() with the PI limit off (GitHub #5), home().
                         For the iris: moveAbs(), moveRel() both ways, home().  Each move must return OK, set
                         currentStep as expected and finish within MOVE_TIME_LIMIT seconds.
    7. Speeds            the same focus move at the lowest and the highest allowed speed; prints the measured speed.
                         The fast move must be faster.  If the measured top speed is well below the requested one,
                         the board limits it (its stored speed range).
    8. IR filter         IRC.state(1) then state(2); you are asked to confirm the filter switched.
    9. Communication     checkBoardCommunication() returns True without reopening the port.
   10. Unplug (asked)    you unplug the USB cable: a move must return an error, not raise an exception.  You plug it
                         back in: the module must reconnect (checkBoardCommunication) and home() must work.  If the
                         port name changed (e.g. COM7 -> COM8, /dev/ttyUSB0 -> /dev/ttyUSB1) the module can't
                         reconnect to it; this is reported.
   11. Close and reopen  close() releases the port (it can be opened again), and a new MCRControl() connects.

Not checked: whether the lens is really at currentStep (the board has no position sensor apart from the PI; watch the
lens or the image).  setCommunicationPath() is never called, because UART or I2C would make the board unreachable
over USB.  writeMotorSetup() is not called (the init functions write the setup as usual).

Run from the project folder with the board connected:
    python tests/HW_test_full_board.py                              default port, TL1250 lens, asks before the unplug test
    python tests/HW_test_full_board.py --port /dev/ttyUSB0 --lens TL410
    python tests/HW_test_full_board.py --no-prompt                   no questions: skips the unplug test and visual checks

At the end the results are saved as a Markdown report, CRA-TR-002_TheiaMCR_<version>_HWTest_<OS>_<date>.md in tests/
(or --out): automatically if all checks passed; if a check failed you are asked whether to save it (with --no-prompt
it is saved).

This needs a real board and moves the lens, so it is a hardware test, not a unit test: the file name starts with
HW_ so run_all_tests.py, unittest discovery and pytest don't run it.
"""

import argparse
import datetime
import os
import platform
import re
import sys
import time

# use the TheiaMCR code in this project (the checked-out branch), not an installed copy
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS_DIR))
import serial
import serial.tools.list_ports
import TheiaMCR
import TheiaMCR.errList as err
from TheiaMCR.TheiaMCR import MCR_FZ_MIN_SPEED, MCR_FZ_MAX_SPEED

DEFAULT_PORT = 'COM7' if sys.platform == 'win32' else '/dev/ttyUSB0'

# lens values from docs/lens-parameters.md: (focus steps, focus PI), (zoom steps, zoom PI), iris steps
LENSES = {
    'TL1250': {'focus': (8390, 7959), 'zoom': (3227, 3119), 'iris': 75},
    'TL410': {'focus': (9353, 8652), 'zoom': (4073, 154), 'iris': 75},
}

MOVE_TIME_LIMIT = 20.0      # seconds; a move (or homing) that takes longer counts as failed
SPEED_TEST_STEPS = 1000     # steps for the focus speed test
SETTLE_TIME = 0.5           # seconds to wait after each move


class Results:
    '''Collect the result of each check and print it straight away.'''

    def __init__(self):
        self.rows = []
        self.section = ''

    def start(self, title):
        self.section = title
        print(f'\n=== {title} ===')

    def add(self, status, check, detail=''):
        self.rows.append((self.section, status, check, detail))
        print(f'  {status:<6} {check}' + (f': {detail}' if detail else ''))
        return status == 'PASS'

    def check(self, condition, check, detail=''):
        return self.add('PASS' if condition else 'FAIL', check, detail)

    def counts(self):
        out = {}
        for row in self.rows:
            out[row[1]] = out.get(row[1], 0) + 1
        return out


def hexBytes(data):
    return ' '.join(f'{b:02x}' for b in data) if data else '(none)'


def ask(args, question):
    '''Ask a yes/no question.  Returns True, False, or None with --no-prompt.'''
    if args.no_prompt:
        return None
    answer = input(f'  >> {question} [y/n] ').strip().lower()
    return answer.startswith('y')


def wait(args, message):
    '''Wait for Enter.  Returns False with --no-prompt.'''
    if args.no_prompt:
        return False
    input(f'  >> {message}  Press Enter to continue... ')
    return True


def samePort(a, b):
    return a.upper() == b.upper() if sys.platform == 'win32' else a == b


def findPort(name):
    for p in serial.tools.list_ports.comports():
        if samePort(p.device, name):
            return p
    return None


def describePort(p):
    if p is None:
        return 'not found'
    usb = f'USB {p.vid:04x}:{p.pid:04x}' if p.vid is not None else 'not a USB device'
    sn = f', USB serial {p.serial_number}' if p.serial_number else ''
    return f'{p.device}: {p.description} ({usb}{sn})'


def timedMove(R, motor, name, call, expectedStep):
    '''Run one move, check its result, currentStep and time.'''
    start = time.monotonic()
    try:
        result = call()
    except Exception as e:
        R.add('FAIL', name, f'raised {type(e).__name__}: {e}')
        return False
    elapsed = time.monotonic() - start
    time.sleep(SETTLE_TIME)
    detail = f'{elapsed:4.1f} s, currentStep {motor.currentStep}'
    if result != err.ERR_OK:
        return R.add('FAIL', name, f'returned {result} ({err.decipher(result)}), {detail}')
    if expectedStep is not None and motor.currentStep != expectedStep:
        return R.add('FAIL', name, f'currentStep {motor.currentStep}, expected {expectedStep} ({elapsed:.1f} s)')
    if elapsed > MOVE_TIME_LIMIT:
        return R.add('FAIL', name, f'took {elapsed:.1f} s (limit {MOVE_TIME_LIMIT:.0f} s)')
    return R.add('PASS', name, detail)


def focusZoomMoves(R, motor, label):
    '''Moves for focus or zoom.  The working side of the PI is below it if PISide is 1, above it if PISide is -1.'''
    pi, side = motor.PIStep, motor.PISide
    away = -side                                      # direction away from the PI, into the working range
    mid = pi // 2 if side == 1 else (pi + motor.maxSteps) // 2
    nearPI = pi + away * 100
    a = pi + away * 1000
    timedMove(R, motor, f'{label} home()', motor.home, pi)
    timedMove(R, motor, f'{label} moveRel({away * 1000}) away from the PI', lambda: motor.moveRel(away * 1000), a)
    timedMove(R, motor, f'{label} moveRel({-away * 300}) toward the PI (backlash correction)',
              lambda: motor.moveRel(-away * 300), a - away * 300)
    timedMove(R, motor, f'{label} moveAbs({mid}) middle of the range', lambda: motor.moveAbs(mid), mid)
    timedMove(R, motor, f'{label} moveAbs({nearPI}) 100 steps from the PI', lambda: motor.moveAbs(nearPI), nearPI)
    timedMove(R, motor, f'{label} moveRel({-away * 500}) past the PI, limit on: stops at the PI',
              lambda: motor.moveRel(-away * 500), pi)
    motor.setRespectLimits(False)
    try:
        timedMove(R, motor, f'{label} moveAbs({mid}) with the PI limit off (GitHub #5)', lambda: motor.moveAbs(mid), mid)
    finally:
        motor.setRespectLimits(True)
    timedMove(R, motor, f'{label} home()', motor.home, pi)


def main():
    parser = argparse.ArgumentParser(description='Extended hardware test for TheiaMCR (real board and lens; the lens moves).')
    parser.add_argument('--port', default=DEFAULT_PORT, help=f'serial port (default {DEFAULT_PORT})')
    parser.add_argument('--lens', default='TL1250', choices=sorted(LENSES), help='lens type (default TL1250)')
    parser.add_argument('--no-prompt', action='store_true', help='ask nothing: skip the unplug test and visual checks')
    parser.add_argument('--verbose', action='store_true', help='log every command sent to the board and its reply')
    parser.add_argument('--out', default=TESTS_DIR,
                        help='folder for the report CRA-TR-002_TheiaMCR_<version>_HWTest_<OS>_<date>.md (default: tests/)')
    args = parser.parse_args()
    lens = LENSES[args.lens]
    R = Results()
    err.clearErrorList()
    osName = {'win32': 'Windows', 'linux': 'Linux', 'darwin': 'macOS'}.get(sys.platform, sys.platform)
    started = datetime.datetime.now()

    print(f'TheiaMCR extended hardware test: {args.lens} lens on {args.port}.  The lens will move.')

    # 1. Environment
    R.start('1. Environment')
    R.add('INFO', 'System', f'{platform.system()} {platform.release()}, Python {platform.python_version()}, '
                            f'pyserial {serial.__version__}, TheiaMCR {TheiaMCR.MCR_REVISION}')
    ports = list(serial.tools.list_ports.comports())
    R.add('INFO', 'Serial ports found', ', '.join(p.device for p in ports) or 'none')
    boardPort = findPort(args.port)
    R.check(boardPort is not None, f'Port {args.port} exists', describePort(boardPort))
    if sys.platform != 'win32' and boardPort is not None:
        R.check(os.access(args.port, os.R_OK | os.W_OK), f'Read/write permission on {args.port}',
                'ok' if os.access(args.port, os.R_OK | os.W_OK)
                else "no permission: add the user to the 'dialout' group (sudo usermod -aG dialout $USER), then log in again")

    # 2. Connect
    R.start('2. Connect')
    start = time.monotonic()
    MCR = TheiaMCR.MCRControl(args.port, communicationDebugLevel=args.verbose, logFiles=False)
    if not R.check(MCR.boardInitialized, 'MCRControl() identifies the board', f'{time.monotonic() - start:.1f} s'):
        MCR.close()
        return finish(R, args, osName, started, None)
    same = TheiaMCR.MCRControl(args.port, logFiles=False)
    R.check(same is MCR, 'A second MCRControl() for the same port returns the same object')

    fw = sn = ''
    try:
        # 3. Board replies
        R.start('3. Board replies')
        raw = bytes(MCR.MCRBoard.com._sendCmd(bytearray([0x76, 0x0D])))
        R.check(len(raw) == 7 and raw[0] == 0x76 and raw[-1] == 0x0D, 'Firmware reply: 7 bytes, 76 ... 0d', hexBytes(raw))
        fw = MCR.MCRBoard.readFWRevision()
        R.check(bool(fw) and int(fw.split('.')[0], 16) >= 5, 'readFWRevision(): major version 5 or later', repr(fw))
        raw = bytes(MCR.MCRBoard.com._sendCmd(bytearray([0x79, 0x0D])))
        R.check(len(raw) == 8 and raw[0] == 0x79 and raw[-1] == 0x0D, 'Serial number reply: 8 bytes, 79 ... 0d', hexBytes(raw))
        sn = MCR.MCRBoard.readBoardSN()
        R.check(bool(re.fullmatch(r'[0-9a-f]{3}-[0-9a-f]{6}', sn)), "readBoardSN(): format 'nnn-nnnnnn'", repr(sn))

        # 4. Second program
        R.start('4. Second program opening the same port')
        try:
            other = serial.Serial(args.port, 115200, timeout=0.1)
            other.close()
            if sys.platform == 'win32':
                R.add('FAIL', 'Second open of the port', 'Windows allowed it (expected "access denied")')
            else:
                R.add('INFO', 'Second open of the port',
                      'allowed: on Linux two programs can open the port at once (documented limitation)')
        except serial.SerialException as e:
            R.add('PASS', 'Second open of the port is refused', str(e).split(':')[0])
        R.check(MCR.checkBoardCommunication(), 'The board still replies afterwards')

        # 5. Motor init
        R.start('5. Motor init (the motors home)')
        for name, call in (('focus', lambda: MCR.focusInit(*lens['focus'])), ('zoom', lambda: MCR.zoomInit(*lens['zoom'])),
                           ('iris', lambda: MCR.irisInit(lens['iris'])), ('IRC', MCR.IRCInit)):
            start = time.monotonic()
            ok = call()
            elapsed = time.monotonic() - start
            R.check(ok and elapsed <= MOVE_TIME_LIMIT, f'{name} init', f'{elapsed:.1f} s')
        expected = {'focus': (MCR.focus, lens['focus'][0], lens['focus'][1]), 'zoom': (MCR.zoom, lens['zoom'][0], lens['zoom'][1]),
                    'iris': (MCR.iris, lens['iris'], 0)}
        for name, (motor, steps, home) in expected.items():
            R.check(motor.currentStep == home, f'{name} currentStep after homing', f'{motor.currentStep} (expected {home})')
            setup = motor.readMotorSetup()
            R.check(setup[0] and setup[4] == steps, f'{name} setup stored on the board',
                    f'maxSteps {setup[4]}, speed range {setup[5]}-{setup[6]}, stops wide/far {setup[2]} tele/near {setup[3]}')

        # 6. Moves
        R.start('6. Moves')
        focusZoomMoves(R, MCR.focus, 'focus')
        focusZoomMoves(R, MCR.zoom, 'zoom')
        iris = MCR.iris
        half = iris.maxSteps // 2
        timedMove(R, iris, 'iris home() (open)', iris.home, 0)
        timedMove(R, iris, f'iris moveAbs({half})', lambda: iris.moveAbs(half), half)
        timedMove(R, iris, 'iris moveRel(10) (close)', lambda: iris.moveRel(10), half + 10)
        timedMove(R, iris, 'iris moveRel(-20) (open)', lambda: iris.moveRel(-20), half - 10)
        timedMove(R, iris, 'iris home() (open)', iris.home, 0)

        # 7. Speeds
        R.start('7. Focus speed')
        focus = MCR.focus
        originalSpeed = focus.currentSpeed
        away = -focus.PISide * SPEED_TEST_STEPS
        rates = {}
        try:
            for speed in (MCR_FZ_MIN_SPEED, MCR_FZ_MAX_SPEED):
                focus.home()
                focus.setMotorSpeed(speed)
                start = time.monotonic()
                result = focus.moveRel(away)
                elapsed = time.monotonic() - start
                rates[speed] = SPEED_TEST_STEPS / elapsed if elapsed > 0 else 0
                R.check(result == err.ERR_OK, f'{SPEED_TEST_STEPS} steps at {speed} pps',
                        f'{elapsed:.2f} s, measured about {rates[speed]:.0f} pps (includes command overhead)')
        finally:
            focus.setMotorSpeed(originalSpeed)
            focus.home()
        if len(rates) == 2:
            lo, hi = rates[MCR_FZ_MIN_SPEED], rates[MCR_FZ_MAX_SPEED]
            R.check(hi > lo * 1.5, 'The fast move is faster than the slow one', f'{lo:.0f} pps vs {hi:.0f} pps')
            if hi < MCR_FZ_MAX_SPEED * 0.6:
                R.add('INFO', f'Top speed below {MCR_FZ_MAX_SPEED} pps',
                      f'measured about {hi:.0f} pps: the board may limit the speed to its stored range (see section 5)')

        # 8. IR filter
        R.start('8. IR filter')
        R.check(MCR.IRC.state(1) == 1, 'IRC.state(1) visible (IR-cut)')
        time.sleep(1)
        R.check(MCR.IRC.state(2) == 2, 'IRC.state(2) clear')
        seen = ask(args, 'Did you see (or hear) the IR filter switch twice?')
        R.add('MANUAL' if seen is None else ('PASS' if seen else 'FAIL'), 'IR filter switched (seen by the tester)')

        # 9. Communication
        R.start('9. Communication check')
        restarts = MCR.boardCommunicationRestarts
        R.check(MCR.checkBoardCommunication(), 'checkBoardCommunication() returns True')
        R.check(MCR.boardCommunicationRestarts == restarts, 'The port was not reopened', f'restarts {MCR.boardCommunicationRestarts}')

        # 10. Unplug
        R.start('10. Unplug and reconnect')
        if args.no_prompt or not ask(args, 'Run the unplug test? You will unplug and reconnect the USB cable.'):
            R.add('SKIP', 'Unplug test', 'not run')
        else:
            usbId = (boardPort.vid, boardPort.pid, boardPort.serial_number) if boardPort else None
            wait(args, 'Unplug the USB cable from the board now.')
            start = time.monotonic()
            try:
                result = MCR.focus.moveRel(-MCR.focus.PISide * 50)
                R.check(result != err.ERR_OK, 'A move with the cable unplugged returns an error',
                        f'{result} ({err.decipher(result)}) after {time.monotonic() - start:.1f} s')
            except Exception as e:
                R.add('FAIL', 'A move with the cable unplugged returns an error', f'raised {type(e).__name__}: {e}')
            try:
                R.check(not MCR.checkBoardCommunication(), 'checkBoardCommunication() returns False while unplugged')
            except Exception as e:
                R.add('FAIL', 'checkBoardCommunication() while unplugged', f'raised {type(e).__name__}: {e}')

            wait(args, 'Plug the USB cable back in and wait about 5 seconds.')
            now = findPort(args.port)
            moved = [p.device for p in serial.tools.list_ports.comports()
                     if usbId and (p.vid, p.pid, p.serial_number) == usbId and not samePort(p.device, args.port)]
            if now is None and moved:
                R.add('FAIL', 'Port name after reconnecting',
                      f'the board is now {moved[0]}, not {args.port}: the module can only reconnect to the same name; '
                      f'close() and create a new MCRControl("{moved[0]}")')
            else:
                R.check(now is not None, 'Port name after reconnecting', describePort(now))
            # checkBoardCommunication() also returns True when it only reopened the port, so confirm with a board reply
            reconnected = False
            for attempt in range(5):
                MCR.checkBoardCommunication()
                if MCR.MCRBoard.readFWRevision():
                    reconnected = True
                    break
                time.sleep(2)
            R.check(reconnected, 'The module reconnects (checkBoardCommunication)', f'restarts {MCR.boardCommunicationRestarts}')
            if reconnected:
                timedMove(R, MCR.focus, 'focus home() after reconnecting (position was unknown)', MCR.focus.home, MCR.focus.PIStep)
    except Exception as e:
        R.add('FAIL', 'Unexpected exception (test stopped)', f'{type(e).__name__}: {e}')
    finally:
        # 11. Close and reopen
        R.start('11. Close and reopen')
        MCR.close()
        try:
            port = serial.Serial(args.port, 115200, timeout=0.1)
            port.close()
            R.add('PASS', 'close() releases the port (it opens again)')
        except serial.SerialException as e:
            R.add('FAIL', 'close() releases the port', str(e))
        MCR2 = TheiaMCR.MCRControl(args.port, logFiles=False)
        R.check(MCR2.boardInitialized and MCR2 is not MCR, 'A new MCRControl() after close() connects')
        MCR2.close()
    return finish(R, args, osName, started, (fw, sn))


def finish(R, args, osName, started, board):
    counts = R.counts()
    summary = ', '.join(f'{counts[k]} {k}' for k in ('PASS', 'FAIL', 'INFO', 'MANUAL', 'SKIP') if k in counts)
    failed = counts.get('FAIL', 0)
    print(f'\n{"ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED"} ({summary})')
    if err.finalError:
        print(f'{len(err.finalError)} errors were saved in the error list (expected during the unplug test):')
        err.printErrorListToLog()
    # all passed: save the report; a check failed: ask (with --no-prompt it is saved so the result isn't lost)
    save = True if not failed else ask(args, 'A check failed. Save the report?')
    if save is False:
        print('Report not saved.')
    else:
        path = writeReport(R, args, osName, started, board, summary, failed)
        print(f'Report saved: {path}')
    return 1 if failed else 0


def writeReport(R, args, osName, started, board, summary, failed):
    version = TheiaMCR.MCR_REVISION.replace('v.', 'v')
    name = f'CRA-TR-002_TheiaMCR_{version}_HWTest_{osName}_{started:%Y-%m-%d}.md'
    path = os.path.join(args.out, name)
    lines = [
        f'# TheiaMCR hardware test ({osName})', '',
        f'- **Date**: {started:%Y-%m-%d %H:%M}',
        f'- **TheiaMCR**: {TheiaMCR.MCR_REVISION}',
        f'- **System**: {platform.system()} {platform.release()}, Python {platform.python_version()}, pyserial {serial.__version__}',
        f'- **Port / lens**: {args.port}, {args.lens}',
        f'- **Board**: firmware {board[0]!r}, serial number {board[1]!r}' if board else '- **Board**: not identified',
        f'- **Result**: {"PASS" if not failed else "FAIL"} ({summary})', '',
        '| Section | Result | Check | Detail |', '|---|---|---|---|',
    ]
    lines += [f'| {s} | {st} | {c} | {d.replace("|", "/")} |' for s, st, c, d in R.rows]
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return path


if __name__ == '__main__':
    sys.exit(main())
