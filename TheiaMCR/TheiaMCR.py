# Theia Technologies MCR control module
# This module allows the user to control the MCR600 series lens control boards.  There are functions to
# initialize the board and motors and to control the movements (relative, absolute, etc).  
# The board must be initizlized first using the MCRControl __init__ function.  Then the motors must
# all be initialize with their steps and limit positions.  The init commands will create instances
# of the motor class for each motor.  
# See more information at https://github.com/cliquot22/TheiaMCR  
#
# (c) 2023-2026 Theia Technologies
# www.TheiaTech.com
# BSD 3-clause license applies

from __future__ import annotations
import serial
import time
import TheiaMCR.errList as err
import logging
from os import path
import TheiaMCR.rotatingLogFiles as rotLogFiles
import sys
import gc
import math
import numbers
from typing import overload

# create a logger instance for this module
log = logging.getLogger(__name__)
log.addHandler(logging.NullHandler())

# internal constants used across the classes in this module.  
MCR_REVISION = 'v.3.5.4'

RESPONSE_READ_TIME = 500                # (ms) max time for the MCR to post a response in the buffer
MCR_FOCUS_MOTOR_ID = 0x01               # motor ID's as specified in the motor control documentation
MCR_ZOOM_MOTOR_ID = 0x02
MCR_IRIS_MOTOR_ID = 0x03
MCR_IRC_MOTOR_ID = 0x04
MCR_FOCUS_ZOOM_MOTORS_IDS = [MCR_FOCUS_MOTOR_ID, MCR_ZOOM_MOTOR_ID]
MCR_STEPPER_MOTORS_IDS = [MCR_FOCUS_MOTOR_ID, MCR_ZOOM_MOTOR_ID, MCR_IRIS_MOTOR_ID]
MCR_FZ_DEFAULT_SPEED = 1200           # (pps) default focus/zoom motor speeds
MCR_FZ_HOME_SPEED = 1200              # (pps) speed to travel to home PI position
MCR_FZ_APPROACH_SPEED = 500           # (pps) slow home approach speed for PI position
MCR_IRIS_DEFAULT_SPEED = 100          # (pps) default iris motor speed
MCR_IRC_DEFAULT_SPEED = 1000          # (pps) IRC default speed = 1ms/pulse
MCR_FZ_MIN_SPEED = 200                # (pps) focus/zoom motor speed range for setMotorSpeed and setHomingSpeed
MCR_FZ_MAX_SPEED = 2000
MCR_IRIS_MIN_SPEED = 10               # (pps) iris motor speed range for setMotorSpeed and setHomingSpeed
MCR_IRIS_MAX_SPEED = 200
MCR_IRC_SWITCH_TIME = 50              # (ms) switch time for IRC
MCR_FZ_MAX_STEPS = 10000              # maximum number of steps for focus/zoom motors
MCR_FZ_MIN_ABS_STEP = -2000           # minimum absolute step for focus/zoom motors
MCR_BACKLASH_OVERSHOOT = 60           # used to remove lens backlash, this should exceed lens maximum backlash amount
MCR_HARDSTOP_TOLERANCE = 200          # additional move amount to be sure to pass home position from hard stop (works best to prevent motor reversing if >100 steps)
MCR_MOVE_REST_TIME = 0.010            # (s) rest time between moves
MCR_MOVE_DONE_REPLY = bytes([0x74, 0x00, 0x0D])     # board reply when a move (0x62, 0x66, 0x73) is done; anything else is a failed move
# reply length (bytes, including the 0x0D end byte) for each command.  The reply is read by its length because data bytes
# can be 0x0A or 0x0D (e.g. a speed of 10).  Replies to other commands are read up to the first 0x0D.
MCR_REPLY_LENGTHS = {
    0x62: 3, 0x66: 3, 0x73: 3,      # moves: 74 00 0D
    0x63: 3,                        # write motor setup: 63 00 0D (00 success, 01 wrong motor ID)
    0x67: 12,                       # read motor setup
    0x76: 7,                        # firmware revision
    0x79: 8,                        # board serial number
}

##### unhandled exception handlier ###############################
_previousExceptHook = sys.excepthook
_moduleDir = path.dirname(path.abspath(__file__))

def _raisedInTheiaMCR(exc_traceback) -> bool:
    '''
    Check if any frame of the traceback is in the TheiaMCR package (otherwise the exception is from the calling program).
    '''
    tb = exc_traceback
    while tb is not None:
        if path.abspath(tb.tb_frame.f_code.co_filename).startswith(_moduleDir):
            return True
        tb = tb.tb_next
    return False

def _hasOutputHandler(logger:logging.Logger) -> bool:
    '''
    Check if the logger (or a parent it propagates to) has a handler that will output the message.  NullHandler does not count.
    '''
    current = logger
    while current is not None:
        if any(not isinstance(h, logging.NullHandler) for h in current.handlers):
            return True
        if not current.propagate:
            return False
        current = current.parent
    return False

def unhandledException(exc_type, exc_value, exc_traceback):
    '''
    Log an unhandled exception (installed as ``sys.excepthook`` when TheiaMCR is imported).

    The log message says whether the exception came from TheiaMCR or from the calling program.  KeyboardInterrupt,
    and exceptions when no logging output is set up, are passed to the previous excepthook so they are not hidden.

    Args:
        exc_type: Exception class.
        exc_value: Exception instance.
        exc_traceback: Traceback of the exception.
    '''
    if issubclass(exc_type, KeyboardInterrupt):
        _previousExceptHook(exc_type, exc_value, exc_traceback)
        return
    source = 'in TheiaMCR' if _raisedInTheiaMCR(exc_traceback) else 'in the calling program (not in TheiaMCR)'
    logger = MCRControl.log if getattr(MCRControl, 'MCRInitialized', False) else log
    if _hasOutputHandler(logger):
        logger.error(f'Unhandled exception {source}', exc_info=(exc_type, exc_value, exc_traceback))
    else:
        # no logging is configured so print the standard traceback instead of silently dropping the exception
        _previousExceptHook(exc_type, exc_value, exc_traceback)
sys.excepthook = unhandledException

##### input parameter checks #####################################
MCR_MAX_COMMAND_VALUE = 0xFFFF        # steps and speeds are sent to the board as 2 bytes

MCR_LOG_VALUE_LENGTH = 40             # maximum characters of a caller value or board reply shown in a log message

def _shortText(text:str, maxLength:int=MCR_LOG_VALUE_LENGTH) -> str:
    '''
    Shorten text for a log message so a very long caller value or board reply can't fill the log.
    '''
    return text if len(text) <= maxLength else f'{text[:maxLength]}... ({len(text)} characters)'

def _checkInt(name:str, value, minValue:int, maxValue:int) -> int | None:
    '''
    Check a numeric input parameter from the calling program before it is used to build a board command.
    Integers and floats are accepted (floats are rounded to the nearest integer).  NaN, infinity, bool, None, strings
    and other types are rejected so they can't crash the module or send an unintended command.
    ### input:
    - name: parameter name for the log message
    - value: the value to check
    - minValue, maxValue: allowed range (inclusive)
    ### return:
    [the value as an integer | None if the value is not a finite number or is out of range]
    '''
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
        MCRControl.log.warning(f'Invalid {name} ({_shortText(repr(value))}), must be a number')
        return None
    value = int(round(value))
    if value < minValue or value > maxValue:
        MCRControl.log.warning(f'{name} ({value}) is outside range {minValue}-{maxValue}')
        return None
    return value

def _checkBool(name:str, value) -> bool | None:
    '''
    Check a True/False input parameter.  True, False, 1, and 0 are accepted.
    ### return:
    [the value as a bool | None if the value is not True/False/1/0]
    '''
    if isinstance(value, numbers.Integral) and value in (0, 1):
        return bool(value)
    MCRControl.log.warning(f'Invalid {name} ({_shortText(repr(value))}), must be True or False')
    return None

def _checkMotorInit(motorName:str, steps, pi, move, accel) -> tuple[int, int, bool, int] | None:
    '''
    Check the focusInit, zoomInit, and irisInit parameters before the motor is initialized.
    ### return:
    [(steps, pi, move, accel) as checked values | None if any parameter is invalid (error is saved)]
    '''
    steps = _checkInt(f'{motorName} steps', steps, 0, MCR_MAX_COMMAND_VALUE)
    pi = _checkInt(f'{motorName} pi', pi, 0, steps) if steps is not None else None
    move = _checkBool(f'{motorName} move', move)
    accel = _checkInt(f'{motorName} accel', accel, 0, MCR_MAX_COMMAND_VALUE)
    if steps is None or pi is None or move is None or accel is None:
        err.saveError(err.ERR_RANGE, err.MOD_MCR, err.errLine())
        return None
    return steps, pi, move, accel

##### wrapper functions to check for initialization ##############
class MCRInitFailed:
    '''
    Stand-in for a motor or board object that is not initialized.

    ``MCR.focus``, ``MCR.zoom``, ``MCR.iris`` and ``MCR.IRC`` are this class until the motor is initialized, and
    ``MCR.MCRBoard`` is this class if the board did not initialize.  Calling any function on it logs an error, adds
    ``ERR_NOT_INIT`` to the error list and returns ``ERR_NOT_INIT`` (-24), so the calling program does not crash.
    The motor variables can be read and have fixed values (``initialized`` is False, the step numbers are 0).
    '''
    # initialization variables to match potential calls to motor class varaibles
    initialized = False
    currentStep = 0
    PIStep = 0
    PISide = -1
    maxSteps = 0
    currentSpeed = 0
    homingSpeed = 0
    respectLimits = False

    def __getattr__(self, name):
        def method(*args, **kwargs):
            MCRControl.log.error(f'{name} cannot be executed because MCRBoard is not initialized.')
            err.saveError(err.ERR_NOT_INIT, err.MOD_MCR, err.errLine())
            return err.ERR_NOT_INIT
        return method
    
#####################################################################################
# MCRControl class
class MCRControl():
    '''
    Connection to one MCR series motor control board, and its motors.

    Create one instance for each board.  Calling ``MCRControl()`` again with the port name of an initialized board
    returns the existing instance.  The class is not thread-safe.

    Attributes:
        focus (motor): Focus motor, after ``focusInit()``.
        zoom (motor): Zoom motor, after ``zoomInit()``.
        iris (motor): Iris motor, after ``irisInit()``.
        IRC (motor): IR-cut filter motor, after ``IRCInit()``.
        MCRBoard (controllerClass): Board functions (firmware revision, serial number, communication path).
        boardInitialized (bool): True if the port is open and a board with firmware 5.x or later replied.  Check this
            after creating the instance.
        boardCommunicationState (bool): True if the last command got a reply from the board.
        boardCommunicationRestarts (int): Number of times the serial port was reopened after a lost connection.
        serialPortName (str): Name of the serial port.
        MCRInitialized (bool): Class variable.  True if the most recently created instance initialized successfully.
        communicationDebugLevel (bool): Class variable.  True to log every command and reply at DEBUG level.
        log (logging.Logger): Class variable.  The module logger, also available as ``TheiaMCR.log``.
    '''
    # pseudo-constants
    communicationDebugLevel = False      # set to True to print debug messages to the console (not recommended for production use)
    log = logging.getLogger(__name__ + '.MCRControl')                          # logger

    # class variables
    MCRInitialized = False
    _instances = {}  # dictionary to store instances by serialPortName

    def __new__(cls, serialPortName, *args, **kwargs):
        '''
        Return the existing instance for the port, or create a new one.

        Args:
            serialPortName: Serial port name.
            *args: Passed on to ``__init__``.
            **kwargs: Passed on to ``__init__``.

        Returns:
            MCRControl: The one instance for this port.
        '''
        serialPortName = cls._normalizePortName(serialPortName)
        if serialPortName in cls._instances:
            return cls._instances[serialPortName]
        instance = super(MCRControl, cls).__new__(cls)
        cls._instances[serialPortName] = instance
        return instance

    @staticmethod
    def _normalizePortName(serialPortName:str) -> str:
        '''
        Windows com port names are not case sensitive ("com10" and "COM10" are the same port) so use upper case
        to keep one instance per port.  Linux port names are case sensitive and are not changed.
        '''
        serialPortName = serialPortName.strip()
        return serialPortName.upper() if sys.platform == 'win32' else serialPortName

    # MCRInit
    def __init__(self, serialPortName:str, moduleDebugLevel:bool=False, communicationDebugLevel:bool=False, logFiles:bool=True):
        '''
        Open the serial port, set up logging and check that an MCR board replies.

        No exception is raised if the board is not found.  Check ``boardInitialized``.  If it is False, call ``close()``
        to release the port before trying again.  The motors are not initialized or moved here.  Call ``focusInit()``,
        ``zoomInit()``, ``irisInit()`` and ``IRCInit()`` for the motors that are used.

        Args:
            serialPortName: Serial port of the board, e.g. ``'COM4'`` or ``'/dev/ttyUSB0'``.  Not case sensitive in Windows.
            moduleDebugLevel: True to show DEBUG messages in the console instead of INFO and higher.
            communicationDebugLevel: True to also log every command and reply (turns on ``moduleDebugLevel``).  Applies to
                all boards.  Not recommended for production use.
            logFiles: True to write the log to two rotating files in the user's local application data folder.
        '''
        serialPortName = MCRControl._normalizePortName(serialPortName)

        # Check if THIS instance has been initialized already (check before resetting the motors so an existing instance keeps them)
        if hasattr(self, '_instanceInitialized') and self._instanceInitialized:
            # Instance was already initialized - check if it's for the same port
            if hasattr(self, 'serialPortName') and self.serialPortName == serialPortName:
                # Same port, already initialized - nothing to do
                MCRControl.log.debug(f'MCRControl already initialized for {serialPortName}')
                return
            # Different port - this shouldn't happen with singleton pattern, but handle it
            MCRControl.log.warning(f'Unexpected: Instance initialized for {self.serialPortName} but called with {serialPortName}')
            return
        
        self.focus: MCRControl.motor | MCRInitFailed = MCRInitFailed()
        self.zoom: MCRControl.motor | MCRInitFailed = MCRInitFailed()
        self.iris: MCRControl.motor | MCRInitFailed = MCRInitFailed()
        self.IRC: MCRControl.motor | MCRInitFailed = MCRInitFailed()
        self.MCRBoard: MCRControl.controllerClass | MCRInitFailed = MCRInitFailed()

        # Mark that we're initializing (before any operations)
        self._instanceInitialized = False
        self.boardInitialized = False
        self.boardCommunicationState = False
        self.boardCommunicationRestarts = 0
        self.serialPort = None
        self.serialPortName = serialPortName
        
        MCRControl.communicationDebugLevel = communicationDebugLevel
        if communicationDebugLevel: moduleDebugLevel = True
        loggingInitSuccess = self._initLogging(moduleDebugLevel, logFiles, serialPortName) 

        # open the com port
        self.com = self.MCRCom(parent=self, serialPortName=serialPortName)
        comInitSuccess = self.com.initialized
        self.serialPort = self.com.serialPort

        # set the initialized flag to allow readFWRevision to be called
        if comInitSuccess >= 0:
            self.boardInitialized = True if self.com.initialized >= 0 else False
            self.MCRBoard = self.controllerClass(parent=self)
            # send a test command to the board to read FW version
            response = self.MCRBoard.readFWRevision()
            # check for blank response (no board response) or a FW revision < 5.x.x.x.x
            if response == None or response == '' or int(response.rsplit('.', -1)[0], 16) < 5:
                MCRControl.log.error("Error: No response received from MCR controller")
                err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                comInitSuccess = err.ERR_NO_COMMUNICATION
            else:
                self.boardCommunicationState = True
        self.boardInitialized = True if comInitSuccess >= 0 else False        # set initialization state

        # ultimate success
        if (comInitSuccess >= 0) and loggingInitSuccess:
            MCRControl.MCRInitialized = True
            self._instanceInitialized = True  # Mark instance as fully initialized
        else:
            MCRControl.log.error('MCRControl initialization failed')
            err.saveError(err.ERR_NOT_INIT, err.MOD_MCR, err.errLine())
            self.focus = MCRInitFailed()
            self.zoom = MCRInitFailed()
            self.iris = MCRInitFailed()
            self.MCRBoard = MCRInitFailed()
            MCRControl.MCRInitialized = False
            self._instanceInitialized = False  # Mark initialization as failed

    # Motor initialization
    @overload
    def focusInit(self, steps:int, pi:int, move:bool=True, accel:int=0, homingSpeed:int=-1, slowHome:bool | None=None) -> bool: ... 
    @overload
    def focusInit(self, steps:int, pi:int, move:bool=True, accel:int=0, homingSpeed:int=-1) -> bool: ...

    def focusInit(self, steps:int, pi:int, move:bool=True, accel:int=0, homingSpeed:int=-1, slowHome:bool | None=None) -> bool:  
        '''
        Initialize the focus motor and, by default, move it to the home (PI) position.

        This writes the step count, limit stop and speed range (100 - 1500 pps) to the board.  The step numbers are in the
        lens specification.

        Args:
            steps: Total number of steps, 0 - 65535.
            pi: Step number of the photo interrupter (PI) home position, 0 - ``steps``.
            move: True to move to the home position now, False to initialize without moving.
            accel: Reserved.  Checked (0 - 65535) but not sent to the board.
            homingSpeed: Speed for ``home()``, 200 - 2000 pps.  Any other value, including the default -1, logs a warning and
                uses 1200 pps.
            slowHome: Deprecated in v.3.4 and ignored.

        Returns:
            bool: True if the motor was initialized.  False if the board is not initialized, a parameter is out of range, or
            the board rejected the setup.  A failed homing move does not change the result: check that ``focus.currentStep``
            equals ``focus.PIStep``, or use ``move=False`` and check the result of ``focus.home()``.
        '''
        if slowHome is not None or homingSpeed == int(True) or homingSpeed == int(False):
            MCRControl.log.warning('focusInit: slowHome parameter is deprecated and no longer supported as of v.3.4')
        if not self.boardInitialized: 
            MCRControl.log.warning(f'focusInit can\'t be called because board isn\'t initialized')
            return False
        params = _checkMotorInit('focus', steps, pi, move, accel)
        if params is None:
            return False
        steps, pi, move, accel = params

        MCRControl.log.debug(f'_init,{MCR_FOCUS_MOTOR_ID}')
        self.focus = self.motor(self, MCR_FOCUS_MOTOR_ID, steps, pi, move=move, accel=accel, homingSpeed=homingSpeed)
        return self.focus.initialized

    @overload
    def zoomInit(self, steps:int, pi:int, move:bool=True, accel:int=0, homingSpeed:int=-1, slowHome:bool | None=None) -> bool: ...  
    @overload
    def zoomInit(self, steps:int, pi:int, move:bool=True, accel:int=0, homingSpeed:int=-1) -> bool: ...

    def zoomInit(self, steps:int, pi:int, move:bool=True, accel:int=0, homingSpeed:int=-1, slowHome:bool | None=None) -> bool: 
        '''
        Initialize the zoom motor and, by default, move it to the home (PI) position.

        This writes the step count, limit stop and speed range (100 - 1500 pps) to the board.  The step numbers are in the
        lens specification.

        Args:
            steps: Total number of steps, 0 - 65535.
            pi: Step number of the photo interrupter (PI) home position, 0 - ``steps``.
            move: True to move to the home position now, False to initialize without moving.
            accel: Reserved.  Checked (0 - 65535) but not sent to the board.
            homingSpeed: Speed for ``home()``, 200 - 2000 pps.  Any other value, including the default -1, logs a warning and
                uses 1200 pps.
            slowHome: Deprecated in v.3.4 and ignored.

        Returns:
            bool: True if the motor was initialized.  False if the board is not initialized, a parameter is out of range, or
            the board rejected the setup.  A failed homing move does not change the result: check that ``zoom.currentStep``
            equals ``zoom.PIStep``, or use ``move=False`` and check the result of ``zoom.home()``.
        '''
        if slowHome is not None or homingSpeed == int(True) or homingSpeed == int(False):
            MCRControl.log.warning('zoomInit: slowHome parameter is deprecated and no longer supported as of v.3.4')
        if not self.boardInitialized: 
            MCRControl.log.warning(f'zoomInit can\'t be called because board isn\'t initialized')
            return False
        params = _checkMotorInit('zoom', steps, pi, move, accel)
        if params is None:
            return False
        steps, pi, move, accel = params

        MCRControl.log.debug(f'_init,{MCR_ZOOM_MOTOR_ID}')
        self.zoom = self.motor(self, MCR_ZOOM_MOTOR_ID, steps, pi, move=move, accel=accel, homingSpeed=homingSpeed)
        return self.zoom.initialized
    
    def irisInit(self, steps:int, move:bool=True, homingSpeed:int=-1) -> bool:
        '''
        Initialize the iris motor and, by default, move it to step 0 (open).

        The iris has no PI switch.  It is homed by driving it the full number of steps to the open hard stop.

        Args:
            steps: Total number of steps, 0 - 65535.
            move: True to move to step 0 now, False to initialize without moving.
            homingSpeed: Speed for ``home()``, 10 - 200 pps.  Any other value, including the default -1, logs a warning and
                uses 100 pps.

        Returns:
            bool: True if the motor was initialized.  False if the board is not initialized, a parameter is out of range, or
            the board rejected the setup.  A failed homing move does not change the result.
        '''
        if not self.boardInitialized: 
            MCRControl.log.warning(f'irisInit can\'t be called because board isn\'t initialized')
            return False
        params = _checkMotorInit('iris', steps, 0, move, 0)
        if params is None:
            return False
        steps, _, move, _ = params

        MCRControl.log.debug(f'_init,{MCR_IRIS_MOTOR_ID}')
        self.iris = self.motor(self, MCR_IRIS_MOTOR_ID, steps, pi=0, move=move, accel=0, homingSpeed=homingSpeed)
        return self.iris.initialized

    # IRCInit
    def IRCInit(self) -> bool:
        '''
        Initialize the IR-cut filter (IRC) motor.  The filter is not moved.

        The IRC is a DC motor.  It is driven for a fixed time (50 ms) by ``IRC.state()`` and has no step position.

        Returns:
            bool: True if the motor was initialized.  False if the board is not initialized or rejected the setup.
        '''
        if not self.boardInitialized: 
            MCRControl.log.warning(f'IRCInit can\'t be called because board isn\'t initialized')
            return False
        
        MCRControl.log.debug(f'_init,{MCR_IRC_MOTOR_ID}')
        self.IRC = self.motor(self, MCR_IRC_MOTOR_ID, pi=0, steps=1000, move=False)
        return self.IRC.initialized
    
    # close log files
    def closeLogFiles(self):
        '''
        Stop writing this board's log files.  Console logging continues.

        The log files can't be reopened.  Close this instance and create a new one to log to the files again.
        '''
        MCRControl.log.debug('_closeLogFiles')
        if self.fileLogHandler:
            self.fileLogHandler.close()
            MCRControl.log.info('TheiaMCR logging file closed')
    
    # close instance
    def close(self):
        '''
        Close the serial port and the log files, and release the motors.

        This instance can't be used afterwards.  Create a new ``MCRControl`` to connect again.  To be sure that Windows
        releases the COM port, also delete the variable and run the garbage collector::

            MCR.close()
            del MCR
            gc.collect()
        '''
        MCRControl.log.debug('_close (exit)')
        
        # Close log handlers first to avoid any interference
        if self.fileLogHandler:
            self.fileLogHandler.close()
            self.fileLogHandler = None
        if self.consoleLogHandler:
            self.consoleLogHandler.close()
            self.consoleLogHandler = None
        
        # Now handle serial port closure
        if self.com and self.com.initialized >= 0:      # initialized is 0 (ERR_OK) when the port opened successfully
            if self.serialPort:
                try:
                    # Flush buffers before closing
                    self.serialPort.flush()
                    self.serialPort.reset_input_buffer()
                    self.serialPort.reset_output_buffer()
                except Exception as e:
                    MCRControl.log.debug(f'Exception during serial port flush: {e}')
                
                try:
                    self.serialPort.close()
                    MCRControl.log.info(f'Serial port {self.serialPortName} closed')
                except Exception as e:
                    MCRControl.log.error(f'Exception during serial port close: {e}')
                
            # Break circular reference and clear all serial port references
            if self.com:
                self.com.serialPort = None
                self.com.parent = None  # Break circular reference
                self.com.initialized = False
            
            # Explicitly delete the serial port object
            if self.serialPort:
                del self.serialPort
            self.serialPort = None
            
            # Clear the com object itself to ensure no lingering references
            self.com = None
            
            # Force garbage collection to release the COM port
            gc.collect()
            
            # Give Windows additional time to release the COM port handle
            # Windows can take longer to fully release serial port resources
            time.sleep(0.5)

        if self.MCRBoard: 
            self.MCRBoard = MCRInitFailed()
        if self.focus: 
            self.focus = MCRInitFailed()
        if self.zoom: 
            self.zoom = MCRInitFailed()
        if self.iris: 
            self.iris = MCRInitFailed()
        
        # Reset initialization flags
        self._instanceInitialized = False
        self.boardInitialized = False
        
        # Remove from instances cache if present
        if hasattr(self, 'serialPortName') and self.serialPortName in MCRControl._instances:
            del MCRControl._instances[self.serialPortName]
            MCRControl.log.debug(f'Removed {self.serialPortName} from instances cache')

    # check and reopen board communication via serial port
    def checkBoardCommunication(self) -> bool:
        '''
        Check that the board replies, and reopen the serial port if it does not.

        After reopening the port the board is not asked again, so True then only means that the port could be opened.
        Call this function a second time to confirm that the board replies.  The motor positions are not known after a lost
        connection, so home the motors.

        Returns:
            bool: True if the board replied or the serial port was reopened.  False if the port could not be reopened or this
            instance is closed.
        '''
        if self.com is None or self.com.initialized < 0:
            return False
        boardCommunication = self.com._verifyCommunication()
        return boardCommunication
    
    ############ internal functions ##############################################################
    # set up logging 
    def _initLogging(self, consoleLog:bool, fileLog:bool, serialPortName:str='') -> bool:
        '''
        Set up the console log and file logging as required. If the file log handler fails to initialize, logging will continue without file output.
        ### input:  
        - consoleLog: set true to see DEBUG level values in the console, otherwise it will be set to INFO level.  
        - fileLog: set true to save logs to a file. 
        - serialPortName: (optional: '') the serial port name for the log file
        ### return:
        - bool: True if logging setup was successful, False otherwise
        '''
        try:
            # set up logging
            self.fileLogHandler = None
            self.consoleLogHandler = None

            if fileLog:
                try:
                    # Set up log files.  Remove the NullHandler if present
                    nullHandlers = [h for h in MCRControl.log.handlers if isinstance(h, logging.NullHandler)]
                    for handler in nullHandlers:
                        MCRControl.log.removeHandler(handler)
                    self.fileLogHandler = rotLogFiles.rotatingLogFiles(MCRControl.log, nameKey=serialPortName)
                    MCRControl.log.debug(f'Log file path {path.split(self.fileLogHandler.filenames[0])[0]}')
                except Exception as e:
                    # the OS error text can include the log file path (and the user name) so it is only logged at DEBUG
                    MCRControl.log.error(f'Failed to set up file logging ({getattr(e, "strerror", None) or type(e).__name__})')
                    MCRControl.log.debug(f'File logging error: {e}')
                    # remove the log file handler if it was added before the error (keep other ports' working handlers)
                    for handler in [h for h in MCRControl.log.handlers if isinstance(h, rotLogFiles.rotatingLogFiles) and getattr(h, 'fileHandle', None) is None]:
                        MCRControl.log.removeHandler(handler)
                    # Continue without file logging, but don't fail completely
                    self.fileLogHandler = None

            try:
                # Remove any existing StreamHandlers to avoid duplicates
                existingHandlers = [h for h in MCRControl.log.handlers if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)]
                for handler in existingHandlers:
                    MCRControl.log.removeHandler(handler)
                
                self.consoleLogHandler = logging.StreamHandler()
                self.consoleLogHandler.setLevel(logging.DEBUG) if consoleLog else self.consoleLogHandler.setLevel(logging.INFO)

                # Copy the formatter from the root logger's StreamHandler
                for handler in logging.root.handlers:
                    if isinstance(handler, logging.StreamHandler):
                        self.consoleLogHandler.setFormatter(handler.formatter)
                        break  # Stop after finding the first StreamHandler
                
                MCRControl.log.addHandler(self.consoleLogHandler)
                # stop the log messages from propogating to additional stream handlers
                MCRControl.log.propagate = False
            except Exception as e:
                MCRControl.log.error(f'Failed to set up console logging: {e}')
                return False

            MCRControl.log.info(f'TheiaMCR module version {MCR_REVISION}')
            MCRControl.log.debug('TheiaMCR module logging level: DEBUG')
            return True

        except Exception as e:
            # Fallback logging if everything fails
            MCRControl.log.error(f'Critical error in _initLogging: {e}')
            return False

    ############## Depricated functions (moved from controllerClass to motor class in v.3.0.0) ###########
    # IRCState
    def IRCState(self, state:int) -> int:
        '''
        Deprecated.  Use ``MCR.IRC.state()``.

        Args:
            state: 1 for the visible (IR-cut) filter, 2 for the clear filter.

        Returns:
            int: New state, or an error code (< 0).
        '''
        MCRControl.log.warning('Depricated TheiaMCR.IRCState, use motor.state instead')
        return self.IRC.state(state)

    ######################################################################################################
    # Motor definition class
    class motor():
        '''
        One motor of the lens: ``MCR.focus``, ``MCR.zoom``, ``MCR.iris`` or ``MCR.IRC``.

        The motor objects are created by ``focusInit()``, ``zoomInit()``, ``irisInit()`` and ``IRCInit()``.  Do not create
        them directly.  Each move waits until the board replies that it is done.

        Attributes:
            initialized (bool): True if the board accepted the motor setup.
            currentStep (int): Current step number, as counted by this module.
            maxSteps (int): Total number of steps.
            PIStep (int): Step number of the photo interrupter (PI) home position.  0 for the iris.
            PISide (int): 1 if the PI is nearer ``maxSteps``, -1 if it is nearer step 0.
            currentSpeed (int): Speed for moves (pps).
            homingSpeed (int): Speed for ``home()`` (pps).
            respectLimits (bool): True if focus and zoom stop at the PI position.
            motorID (int): Motor number on the board: 1 focus, 2 zoom, 3 iris, 4 IRC.
            acceleration (int): Reserved, not sent to the board.
        '''
        # initialize the parameters of the motor
        def __init__(self, parent, motorID:int, steps:int, pi:int, move:bool=True, accel:int=0, homingSpeed:int=-1):
            '''
            Write the motor setup to the board and, by default, move to the home position.

            Args:
                parent: The ``MCRControl`` instance.
                motorID: 1 focus, 2 zoom, 3 iris, 4 IRC.
                steps: Total number of steps.
                pi: Step number of the PI home position.
                move: True to move to the home position (not for the IRC).
                accel: Reserved, not sent to the board.
                homingSpeed: Speed for ``home()`` (pps).  The default speed is used if it is out of range.
            '''
            self.parent = parent
            self.com = parent.MCRCom(parent)
            self.motorID = motorID
            self.PIStep = pi
            self.currentStep = 0
            self.maxSteps = steps
            self.respectLimits = True
            # set acceleration
            self.acceleration = accel << 3 | 0x01

            # set PI side
            if (steps - pi) < pi:
                self.PISide = 1
            else:
                self.PISide = -1

            # set the motor speed range
            speedRange = 0
            if self.motorID in MCR_FOCUS_ZOOM_MOTORS_IDS:
                self.currentSpeed = MCR_FZ_DEFAULT_SPEED
                res = self.setHomingSpeed(homingSpeed)
                if res != err.ERR_OK:
                    self.homingSpeed = MCR_FZ_HOME_SPEED
                speedRange = 1
            elif self.motorID == MCR_IRIS_MOTOR_ID:
                self.currentSpeed = MCR_IRIS_DEFAULT_SPEED
                res = self.setHomingSpeed(homingSpeed)
                if res != err.ERR_OK:
                    self.homingSpeed = MCR_IRIS_DEFAULT_SPEED
            else:
                self.currentSpeed = MCR_IRC_DEFAULT_SPEED
                self.homingSpeed = MCR_IRC_DEFAULT_SPEED
                speedRange = 2      # IRC: 10-1000 pps (speedRange 0 is the iris range)

            # initialize the motor control board instance for sending the commands
            self.MCRBoard = MCRControl.controllerClass(parent=self.parent)
            success = self._motorInit(pi=self.PIStep, steps=self.maxSteps, speedRange=speedRange)
            if not success:
                MCRControl.log.error('Motor not initialized')
                err.saveError(err.ERR_NOT_INIT, err.MOD_MCR, err.errLine())
            else:
                error = err.ERR_OK
            self.initialized = success

            # move the motor to the home position (PI limit switch)
            if move and motorID != MCR_IRC_MOTOR_ID:
                error = self.home()
                if error != 0:
                    err.saveError(error, err.MOD_MCR, err.errLine())

        # Home
        def home(self) -> int:
            '''
            Move the motor to its home position and set ``currentStep`` to ``PIStep``.

            Focus and zoom move to the PI switch at ``homingSpeed``.  If the motor is past the PI it backs away first.  If
            ``respectLimits`` is False the limit is turned on for this move and then off again.  The iris moves to the open
            hard stop (step 0) at ``homingSpeed``.  Moves after homing use ``currentSpeed``.

            Returns:
                int: ``ERR_OK`` (0), ``ERR_BAD_MOVE`` (-62) if the move failed, or ``ERR_NOT_SUPPORTED`` (-73) for the IRC.
            '''
            MCRControl.log.debug(f'_home,{self.motorID}')
            if self.motorID not in MCR_STEPPER_MOTORS_IDS: 
                MCRControl.log.warning(f'"home" function not supported by motor {self.motorID}')
                return err.ERR_NOT_SUPPORTED

            # store current state of limit switches
            setIgnoreLimitsToFalse = False
            if not self.respectLimits:
                # reset respectLimits back to false after home
                setIgnoreLimitsToFalse = True
                self.setRespectLimits(True)

            # homing uses homingSpeed (all stepper motors).  currentSpeed is not changed, so moves after homing run at the normal speed
            # if the step count is beyond the PI position, move back a bit first
            if (self.PISide == 1 and self.currentStep > self.PIStep) or (self.PISide == -1 and self.currentStep < self.PIStep):
                # move away from PI first
                awaySteps = abs(self.currentStep - self.PIStep) + MCR_HARDSTOP_TOLERANCE
                success = self._motorMove(steps=-awaySteps * self.PISide, speed=self.homingSpeed, acceleration=self.acceleration)
                time.sleep(MCR_MOVE_REST_TIME)
                if not success:
                    MCRControl.log.error(f"Error: Motor 0x{self.motorID:02X} PI right-siding error")
                    err.saveError(err.ERR_BAD_MOVE, err.MOD_MCR, err.errLine())
                    return err.ERR_BAD_MOVE
            
            # move the motor to home PI position
            success = self._motorMoveTo(finalStep=self.PIStep, speed=self.homingSpeed, acceleration=self.acceleration)

            # reset the respect limit state
            if setIgnoreLimitsToFalse: self.setRespectLimits(False)
            if not success:
                MCRControl.log.error(f"Error: Motor 0x{self.motorID:02X} move error")
                err.saveError(err.ERR_BAD_MOVE, err.MOD_MCR, err.errLine())
                return err.ERR_BAD_MOVE
            self.currentStep = self.PIStep
            MCRControl.log.debug(f'_finalStep,{self.motorID},,{self.currentStep}')
            return err.ERR_OK
        
        # moveAbs
        def moveAbs(self, step:int) -> int:
            '''
            Move the motor to a step number.

            Focus and zoom move to the PI home position first and then to the step.  The iris moves to the open hard stop
            first.  The result does not depend on the starting position.  If ``respectLimits`` is False, the limit is turned
            on for the move by way of the PI (the board command homes on the PI) and off again before any move past the PI.

            Keep focus and zoom targets on the near side of the PI.  If the target is past the PI and ``respectLimits`` is True,
            a warning is logged but ``currentStep`` is still set to the requested step, so it may not match the lens.  The PI is
            outside the design range of the motors, so there should be no reason to move past it.

            Args:
                step: Target step, 0 - 10000.  Floats are rounded.  A target above ``maxSteps`` is changed to ``maxSteps``.

            Returns:
                int: ``ERR_OK`` (0), ``ERR_BAD_MOVE`` (-62) if the move failed, ``ERR_RANGE`` (-69) if the step is not a number or is
                out of range (nothing is sent), or ``ERR_NOT_SUPPORTED`` (-73) for the IRC.
            '''
            MCRControl.log.debug(f'_moveAbs,{self.motorID},{step}')
            if self.motorID not in MCR_STEPPER_MOTORS_IDS: 
                MCRControl.log.warning(f'"moveAbs" function not supported by motor {self.motorID}')
                return err.ERR_NOT_SUPPORTED

            checkedStep = _checkInt('moveAbs step', step, MCR_FZ_MIN_ABS_STEP, MCR_FZ_MAX_STEPS)
            if checkedStep is None:
                return err.ERR_RANGE
            step = checkedStep
            if step < 0:
                MCRControl.log.warning("Warning: Target step cannot be negative")
                return err.ERR_RANGE
            
            # check for limits
            if step > self.maxSteps:
                MCRControl.log.warning(f'Warning: Target step exceeds max steps and will be limited to {self.maxSteps})')
                step = self.maxSteps
            elif step < 0:
                MCRControl.log.warning("Warning: Target step cannot be negative and will be limited to 0")
                step = 0
            
            # check if step is past PI position
            # NOTE: the PI is outside the design range of the motors so there should be no reason to move beyond the PI step
            # (to be confirmed for all lenses)
            additionalMoveSteps = 0
            if (self.PISide == 1 and step > self.PIStep) or (self.PISide == -1 and step < self.PIStep):
                if self.respectLimits:
                    MCRControl.log.warning("Warning: Target step exceeds PI position and respectLimits is True. Motor will stop at PI position.")
                    additionalMoveSteps = 0
                else:
                    additionalMoveSteps = step - self.PIStep

            # if the current step count is beyond the PI position, move back a bit first
            if (self.PISide == 1 and self.currentStep > self.PIStep) or (self.PISide == -1 and self.currentStep < self.PIStep):
                # move away from PI first
                awaySteps = abs(self.currentStep - self.PIStep) + MCR_HARDSTOP_TOLERANCE
                success = self._motorMove(steps=-awaySteps * self.PISide, speed=self.currentSpeed, acceleration=self.acceleration)
                time.sleep(MCR_MOVE_REST_TIME)
                if not success:
                    MCRControl.log.error(f"Error: Motor 0x{self.motorID:02X} PI right-siding error")
                    err.saveError(err.ERR_BAD_MOVE, err.MOD_MCR, err.errLine())
                    return err.ERR_BAD_MOVE

            # move to absolute position.  The 0x73 command homes on the PI, so the PI limit must be on for this move: after
            # setRespectLimits(False) it is off in the board until it is changed again (GitHub issue #5)
            restoreLimitsOff = False
            if not self.respectLimits and self.motorID in MCR_FOCUS_ZOOM_MOTORS_IDS:
                restoreLimitsOff = True
                self.setRespectLimits(True)
            # a target past the PI is reached in 2 moves: to the PI here, then the additional steps below
            moveToStep = self.PIStep if additionalMoveSteps != 0 else step
            success = self._motorMoveTo(finalStep=moveToStep, speed=self.currentSpeed, acceleration=self.acceleration)
            # turn the limit off again before the move past the PI (and to keep the setting the calling program chose)
            if restoreLimitsOff: self.setRespectLimits(False)
            if not success:
                MCRControl.log.error(f"Error: Motor 0x{self.motorID:02X} move error")
                err.saveError(err.ERR_BAD_MOVE, err.MOD_MCR, err.errLine())
                return err.ERR_BAD_MOVE
            
            # move additional steps if needed (beyond PI position)
            if additionalMoveSteps != 0:
                time.sleep(MCR_MOVE_REST_TIME)
                success = self._motorMove(steps=additionalMoveSteps, speed=self.currentSpeed, acceleration=self.acceleration)
                if not success:
                    MCRControl.log.error(f"Error: Motor 0x{self.motorID:02X} past-PI move error")
                    err.saveError(err.ERR_BAD_MOVE, err.MOD_MCR, err.errLine())
                    return err.ERR_BAD_MOVE
                
            # the step counter has been reset since the motor triggered the PI home position
            self.currentStep = step
            MCRControl.log.debug(f'_finalStep,{self.motorID},,{self.currentStep}')
            return err.ERR_OK
        
        # moveRel
        def moveRel(self, steps:int, correctForBL:bool=True) -> int:
            '''
            Move the motor by a number of steps from the current position.

            Positive steps move toward ``maxSteps`` and negative steps toward 0.  If ``respectLimits`` is True the move is
            shortened to stop at the PI position, at step 0 or at ``maxSteps``.  If it is False the move is not shortened and can
            reach a hard stop.  ``currentStep`` is then wrong until the motor is homed.

            A failed relative move is not sent again, because it may have run although the board's reply was lost: then
            ``currentStep`` is not changed and may not match the lens.  Use ``home()`` or ``moveAbs()`` to get a known position.

            Args:
                steps: Number of steps, -10000 to 10000.  Floats are rounded.  0 does nothing.
                correctForBL: True to correct for lens backlash on moves toward the PI: the motor goes up to 60 steps past the
                    target and comes back.  The correction is made smaller if it would pass the PI (or the end of the range
                    if ``respectLimits`` is False).  Not used for the iris.

            Returns:
                int: ``ERR_OK`` (0), ``ERR_BAD_MOVE`` (-62) if the move failed, ``ERR_RANGE`` (-69) if a parameter is invalid (nothing
                is sent), or ``ERR_NOT_SUPPORTED`` (-73) for the IRC.
            '''
            MCRControl.log.debug(f'_moveRel,{self.motorID},{steps}')
            if self.motorID not in MCR_STEPPER_MOTORS_IDS:
                MCRControl.log.warning(f'"moveRel" function not supported by motor {self.motorID}')
                return err.ERR_NOT_SUPPORTED

            # the backlash overshoot is added to the move so leave room for it in the 2 byte step value
            checkedSteps = _checkInt('moveRel steps', steps, -MCR_FZ_MAX_STEPS, MCR_FZ_MAX_STEPS)
            checkedBL = _checkBool('moveRel correctForBL', correctForBL)
            if checkedSteps is None or checkedBL is None:
                return err.ERR_RANGE
            steps, correctForBL = checkedSteps, checkedBL

            if steps == 0:
                return err.ERR_OK

            # check for limits
            limit, steps = self._checkLimits(steps, self.respectLimits)
            if self.respectLimits and (limit != 0):
                MCRControl.log.warning(f'Limiting focus relative steps to {steps}')

            # move the motor
            success = False
            if correctForBL and self.motorID in MCR_FOCUS_ZOOM_MOTORS_IDS and (steps * self.PISide > 0):
                # moving towards PI, add backlash adjustment and keep any moves within PI limit or min/max limits
                # (the PI can be at the high end or the low end of the range so PISide gives the direction)
                limitStep = self.PIStep if self.respectLimits else (self.maxSteps if self.PISide == 1 else 0)
                stepsToLimit = (limitStep - (self.currentStep + steps)) * self.PISide
                blCorrection = max(0, min(MCR_BACKLASH_OVERSHOOT, stepsToLimit))

                success = self._motorMove(steps + self.PISide * blCorrection, self.currentSpeed, self.acceleration)
                if success and blCorrection > 0: 
                    # move back by the BL correction amount
                    time.sleep(MCR_MOVE_REST_TIME)
                    success = self._motorMove(-self.PISide * blCorrection, self.currentSpeed, self.acceleration)
            else:
                # no need for backlash adjustment
                success = self._motorMove(steps, self.currentSpeed, self.acceleration)
                
            if not success:
                MCRControl.log.error(f"Error: Motor 0x{self.motorID:02X} move error")
                err.saveError(err.ERR_BAD_MOVE, err.MOD_MCR, err.errLine())
                return err.ERR_BAD_MOVE
            
            self.currentStep += steps
            MCRControl.log.debug(f'_finalStep,{self.motorID},,{self.currentStep}')
            return err.ERR_OK
        
        # IRCState
        def state(self, state:int) -> int:
            '''
            Switch the IR-cut filter (IRC motor only).

            Args:
                state: 1 for the visible (IR-cut) filter, 2 for the clear filter.  Some lens models have other filters.

            Returns:
                int: New state (1 or 2), or an error code: ``ERR_BAD_MOVE`` (-62) if the move failed, ``ERR_RANGE`` (-69) if the
                state is not 1 or 2, or ``ERR_NOT_SUPPORTED`` (-73) for the other motors.
            '''
            MCRControl.log.debug(f'_state,{self.motorID},{state}')
            if self.motorID != MCR_IRC_MOTOR_ID:
                MCRControl.log.warning(f'"state" function not supported by motor {self.motorID}')
                return err.ERR_NOT_SUPPORTED
            checkedState = _checkInt('IRC state', state, 1, 2)
            if checkedState is None:
                return err.ERR_RANGE
            state = checkedState

            sw = MCR_IRC_SWITCH_TIME  ## move in positive direction
            if state == 1:
                sw *= -1                ## move in negative direction
            success = self._motorMove(steps=sw, speed=MCR_IRC_DEFAULT_SPEED)

            if not success: 
                MCRControl.log.error("Error: IRC move error")
                err.saveError(err.ERR_BAD_MOVE, err.MOD_MCR, err.errLine())
                return err.ERR_BAD_MOVE
            return state
        
        # setRespectLimits
        def setRespectLimits(self, state:bool) -> bool | None:
            '''
            Turn the PI limit on or off (focus and zoom only).

            With the limit on, the motor stops at the PI position.  With it off, the motor can move past the PI to the hard stop.
            The PI is outside the design range of the motors, so there should be no reason to turn the limit off in normal use.
            This also changes the limit stop setting in the board memory, until it is changed again or the motor is initialized.

            Args:
                state: True to stop at the PI position, False to allow moves past it.

            Returns:
                bool | None: The ``respectLimits`` setting (not changed if ``state`` is not True or False), or None for the iris
                and IRC.  A failed write to the board is only reported in the log and the error list.
            '''
            if self.motorID not in MCR_FOCUS_ZOOM_MOTORS_IDS:
                MCRControl.log.info('No PI for this motor')
                return None
            checkedState = _checkBool('setRespectLimits state', state)
            if checkedState is None:
                return self.respectLimits
            state = checkedState

            # NOTE: the PI is outside the design range of the motors so there should be no reason to turn the limit off
            # and move beyond the PI step in normal use (to be confirmed for all lenses)
            MCRControl.log.info(f'PI limit for {"focus" if self.motorID == MCR_FOCUS_MOTOR_ID else "zoom"} set to {state}')
            self.respectLimits = state
            self._regardLimits(state, self.PISide)
            return self.respectLimits

        # setMotorSpeed
        def setMotorSpeed(self, speed) -> int:
            '''
            Set the speed for ``moveAbs()`` and ``moveRel()``.

            The speed is stored in this module, not on the board.  It has no effect on the IRC.

            Args:
                speed: Speed in pulses (steps) per second: 200 - 2000 for focus and zoom, 10 - 200 for the iris.

            Returns:
                int: ``ERR_OK`` (0), or ``ERR_RANGE`` (-69) if the speed is out of range (the speed is not changed).
            '''
            if self.motorID in {MCR_FOCUS_MOTOR_ID, MCR_ZOOM_MOTOR_ID}:
                checkedSpeed = _checkInt('Requested speed', speed, MCR_FZ_MIN_SPEED, MCR_FZ_MAX_SPEED)
            elif self.motorID == MCR_IRIS_MOTOR_ID:
                checkedSpeed = _checkInt('Requested speed', speed, MCR_IRIS_MIN_SPEED, MCR_IRIS_MAX_SPEED)
            else:
                checkedSpeed = _checkInt('Requested speed', speed, 1, 2)
            if checkedSpeed is None:
                return err.ERR_RANGE
            self.currentSpeed = checkedSpeed
            MCRControl.log.debug(f'_finalSpeed,{self.motorID},,{self.currentSpeed}')
            return err.ERR_OK

        # setHomingSpeed
        def setHomingSpeed(self, speed) -> int:
            '''
            Set the speed for ``home()``.  The speed for other moves is not changed.

            The speed is stored in this module, not on the board.  It has no effect on the IRC.

            Args:
                speed: Speed in pulses (steps) per second: 200 - 2000 for focus and zoom, 10 - 200 for the iris.

            Returns:
                int: ``ERR_OK`` (0), or ``ERR_RANGE`` (-69) if the speed is out of range (the speed is not changed).
            '''
            if self.motorID in {MCR_FOCUS_MOTOR_ID, MCR_ZOOM_MOTOR_ID}:
                checkedSpeed = _checkInt('Requested speed', speed, MCR_FZ_MIN_SPEED, MCR_FZ_MAX_SPEED)
            elif self.motorID == MCR_IRIS_MOTOR_ID:
                checkedSpeed = _checkInt('Requested speed', speed, MCR_IRIS_MIN_SPEED, MCR_IRIS_MAX_SPEED)
            else:
                checkedSpeed = _checkInt('Requested speed', speed, 1, 2)
            if checkedSpeed is None:
                return err.ERR_RANGE
            self.homingSpeed = checkedSpeed
            MCRControl.log.debug(f'_homingSpeed,{self.motorID},,{self.homingSpeed}')
            return err.ERR_OK

        # read/write motor configurations to EEPROM
        # MCRReadConfig
        def readMotorSetup(self) -> tuple[bool, int, bool, bool, int, int, int, int]:
            '''
            Read the motor setup stored in the board memory.

            Returns:
                tuple[bool, int, bool, bool, int, int, int, int]: Eight values:

                - success: True if the board returned a valid reply.
                - motorType: 0 stepper motor, 1 DC motor.
                - useWideFarStop: True if the limit stop at the wide/far (``maxSteps``) end is used.
                - useTeleNearStop: True if the limit stop at the tele/near (step 0) end is used.
                - maxSteps: Total number of steps.
                - minSpeed: Minimum speed (pps).
                - maxSpeed: Maximum speed (pps).
                - error: ``ERR_OK`` (0) or an error code.

                If success is False the numbers are -1 and the stops are False.
            '''
            command = bytearray(3)
            command[0] = 0x67
            command[1] = self.motorID
            command[2] = 0x0D
            response = self.com._sendCmd(command)

            # Check against invalid motor id
            # [0x67, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x0D]
            if response[1] == 0xFF:
                MCRControl.log.error("Error: controller responded with invalid motor id")
                err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                return False, -1, False, False, -1, -1, -1, err.ERR_NO_COMMUNICATION

            try:
                # Parse the response
                (
                    commandId,
                    motorId,
                    motorType,
                    useWideFarStop,
                    useTeleNearStop,
                    maxStepsMsb,
                    maxStepsLsb,
                    minSpeedMsb,
                    minSpeedLsb,
                    maxSpeedMsb,
                    maxSpeedLsb,
                    _,  # carriage return
                ) = response
            except ValueError as e:
                MCRControl.log.error(f"Failed to parse read motor values response [{_shortText(', '.join([f'{int(x):02X}' for x in response]))}] ({e})")
                if self.parent.boardCommunicationState:
                    # no response or incorrect response from the board
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                    return False, -1, False, False, -1, -1, -1, err.ERR_NO_COMMUNICATION
                else:
                    # serial port communication is not initialized
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                    return False, -1, False, False, -1, -1, -1, err.ERR_SERIAL_PORT
            
            # combine the MSB and LSB bytes to get values
            maxSteps = (maxStepsMsb << 8) | maxStepsLsb
            minSpeed = (minSpeedMsb << 8) | minSpeedLsb
            maxSpeed = (maxSpeedMsb << 8) | maxSpeedLsb
            
            return True, int(motorType), bool(useWideFarStop), bool(useTeleNearStop), int(maxSteps), int(minSpeed), int(maxSpeed), err.ERR_OK

        # MCRWriteConfig
        def writeMotorSetup(self, useWideFarStop:bool, useTeleNearStop:bool, maxSteps:int, minSpeed:int, maxSpeed:int) -> bool:
            '''
            Write the motor setup to the board memory.  It is kept when the board is powered off.

            The motor init functions write their own setup, so call this after initializing the motor.  The variables of this
            object (``maxSteps`` etc.) are not changed.  Wrong values can stop the lens moving correctly.

            Args:
                useWideFarStop: True to use the limit stop at the wide/far (``maxSteps``) end.
                useTeleNearStop: True to use the limit stop at the tele/near (step 0) end.
                maxSteps: Total number of steps, 1 - 65535.
                minSpeed: Minimum speed in pps, 1 - 65535.
                maxSpeed: Maximum speed in pps, 1 - 65535.

            Returns:
                bool: True if the board confirmed the setup.  False if a parameter is invalid (nothing is sent) or the board did not
                confirm.
            '''
            MCRControl.log.debug(f'_writeMotorSetup,{self.motorID},{useWideFarStop},{useTeleNearStop},{maxSteps},{minSpeed},{maxSpeed}')
            # check the inputs before they are written to the board EEPROM
            checkedWideFar = _checkBool('useWideFarStop', useWideFarStop)
            checkedTeleNear = _checkBool('useTeleNearStop', useTeleNearStop)
            checkedMaxSteps = _checkInt('maxSteps', maxSteps, 1, MCR_MAX_COMMAND_VALUE)
            checkedMinSpeed = _checkInt('minSpeed', minSpeed, 1, MCR_MAX_COMMAND_VALUE)
            checkedMaxSpeed = _checkInt('maxSpeed', maxSpeed, 1, MCR_MAX_COMMAND_VALUE)
            if None in (checkedWideFar, checkedTeleNear, checkedMaxSteps, checkedMinSpeed, checkedMaxSpeed):
                err.saveError(err.ERR_RANGE, err.MOD_MCR, err.errLine())
                return False
            useWideFarStop, useTeleNearStop = checkedWideFar, checkedTeleNear # type: ignore (already checked for None)
            maxSteps, minSpeed, maxSpeed = checkedMaxSteps, checkedMinSpeed, checkedMaxSpeed # type: ignore (already checked for None)
            # check the motor type (stepper or DC)
            motorType = 0x01 if self.motorID == MCR_IRC_MOTOR_ID else 0x00

            # structure the command
            command = bytearray(12)
            command[0] = 0x63
            command[1] = self.motorID
            command[2] = motorType
            command[3] = int(useWideFarStop)
            command[4] = int(useTeleNearStop)
            command[5] = (maxSteps >> 8) & 0xFF
            command[6] = maxSteps & 0xFF
            command[7] = (minSpeed >> 8) & 0xFF
            command[8] = minSpeed & 0xFF
            command[9] = (maxSpeed >> 8) & 0xFF
            command[10] = maxSpeed & 0xFF
            command[11] = 0x0D
            response = self.com._sendCmd(command)

            # check the response
            if response[1] != 0x00:
                MCRControl.log.error("Error: Write motor values failed")
                if self.parent.boardCommunicationState:
                    # no response or incorrect response from the board
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                else:
                    # serial port communication is not initialized
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                return False
            return True

        ############ internal functions ##############################################################
        # checkLimits
        def _checkLimits(self, steps:int, limitStep:bool=False) -> tuple[int, int]:
            '''
            Check if the target step will exceed limits or hard stop positions.  
            if limitStep is True the requested step number will be changed so it doesn't exceed
            the PI limit switch or hard stop positions.  If it is set to False, there will only be a 
            warning but the number of steps won't be changed.  
            ### input: 
            - steps: target steps
            - limitStep: (optional, False) set True to limit steps, False to only warn
            ### return: 
            [
                return value (
                    2: steps exceed maximum steps  |
                    1: steps exceed high PI  |
                    0: steps will not cause exceeding limits |
                    -1: steps exceed low PI  |
                    -2: steps exceed minimum steps),
                corrected number of steps
            ]
            '''
            retSteps = steps
            retVal = 0
            if limitStep and (self.PISide > 0) and (self.currentStep + steps > self.PIStep):
                if limitStep:
                    retSteps = max(self.PIStep - self.currentStep, 0)
                MCRControl.log.warning(f"Warn: steps exceeds PI {self.PIStep}")
                retVal = 1
            elif limitStep and (self.PISide < 0) and (self.currentStep + steps < self.PIStep):
                if limitStep:
                    retSteps = min(self.PIStep - self.currentStep, 0)
                MCRControl.log.warning(f"Warn: steps exceeds low PI {self.PIStep}")
                retVal = -1
            elif self.currentStep + steps > self.maxSteps:
                if limitStep:
                    retSteps = max(self.maxSteps - self.currentStep, 0)
                MCRControl.log.warning(f"Warn: steps exceeds maximum {self.maxSteps}")
                retVal = 2
            elif self.currentStep + steps < 0:
                if limitStep:
                    retSteps = min(-self.currentStep, 0)
                MCRControl.log.warning(f"Warn: steps exceeds minimum 0")
                retVal = -2
            return retVal, retSteps
        
        # MCRMotorInit
        def _motorInit(self, steps:int, pi:int, speedRange:int) -> bool:
            '''
            Initialize motor. 
            Initialize steps and speeds.  No motor movement is done.  See the motor control specification document
            for more information.  
            Initialization byte array: 
            [setup cmd, motor ID, motor type, left stop, right stop, steps (2), min speed (2), max speed (2), CR]
            ### input: 
            - steps: max number of steps
            - pi: pi step number
            - speedRange: 0: slow speed range 10-200 pps (iris) | 1: fast speed range 100-1500 pps (focus/zoom) | other: 10-1000 pps (IRC)
            ### return: 
            [success]
            '''
            steps = int(steps)
            pi = int(pi)
            motorType = 0x01 if self.motorID == MCR_IRC_MOTOR_ID else 0x00

            cmd = bytearray(12)
            cmd[0] = 0x63
            cmd[1] = self.motorID
            cmd[2] = motorType
            cmd[3] = 0
            cmd[4] = 0
            cmd[11] = 0x0D

            if speedRange == 1:
                # focus/zoom motor speed range.  min (100) and max (1500) speeds
                cmd[7] = 0
                cmd[8] = 0x64
                cmd[9] = 0x05
                cmd[10] = 0xDC
            elif speedRange == 0:
                # iris motor speed range.  min (10) and max (200) speeds
                cmd[7] = 0
                cmd[8] = 0x0A
                cmd[9] = 0
                cmd[10] = 0xC8
            else: 
                # IRC motor speed range.  min (10) and max (1000) speeds (in steps per second)
                cmd[7] = 0
                cmd[8] = 0x0A
                cmd[9] = 0x03
                cmd[10] = 0xE8
            
            if self.motorID in MCR_FOCUS_ZOOM_MOTORS_IDS:
                # check for stop positions: wide/far at high motor steps. wide/far are at low motor steps
                # check if PI is closer to low (0) or high (max) side
                if (steps - pi) < pi:
                    # use left stop (max)
                    cmd[3] = 1
                else:
                    # use right stop (0)
                    cmd[4] = 1

            # max steps
            # convert integers to bytes and copy
            bSteps = int(steps).to_bytes(2, 'big')
            cmd[5] = bSteps[0]
            cmd[6] = bSteps[1]

            # send the command
            response = bytearray(12)
            response = self.com._sendCmd(cmd)

            success = True
            if response[1] == 0x01:
                MCRControl.log.error("Error: Motor init failed")
                if self.parent.boardCommunicationState:
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                else:
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                success = False
            return success
        
        # MCRMove
        def _motorMoveTo(self, finalStep:int, speed:int, acceleration:int=0) -> bool:
            '''
            Move the focus or zoom motor to an absolute step position using the built-in FW function 0x73.  This will move to the final step position.  
            For this built-in function, the PI position is always at step 0 so the final step must be adjusted accordingly.

            For iris motor there is no home trigger so move the total number of steps.  
            ### input:  
            - finalStep: final step position to move to
            - speed: (pps) motor speed
            - acceleration (optional: 0): motor start/stop acceleration steps (See the motor control documentation to see if this acceleration is supported in the firmware)
            ### return: 
            [success]
            '''
            if finalStep < 0:
                MCRControl.log.error("Error: final step must be positive for absolute move")
                return False
            
            if self.motorID is MCR_IRIS_MOTOR_ID:
                # move iris home first
                waitTime = int((self.maxSteps / speed) * 1000 * 1.15)
                success = self._motorMoveCommand(FWCommand = 0x66, steps = self.maxSteps, speed = speed, waitTime = waitTime)
                if finalStep == 0:
                    return success
                cmd = 0x62
                step = finalStep
            else:
                cmd = 0x73
                step = abs(self.PIStep - finalStep)

            # maximum wait time is the full range plus the distance to the final step plus 30% extra time
            waitTime = int(((step + self.maxSteps) / speed) * 1000 * 1.30)  

            success = self._motorMoveCommand(FWCommand=cmd, steps=step, speed=speed, acceleration=acceleration, waitTime=waitTime)
            return success

        def _motorMove(self, steps:int, speed:int, acceleration:int=0) -> bool:
            '''
            Send the move command byte string. 
            Move the motor by a number of steps.  
            (NOTE: Iris step direction for MCR is reversed (0x66(+) is iris closed) so invert step direction before moving).  
            
            If the move failed, check self.parent.boardCommunicationState to see if the board is still connected.  
            If communication is still active, consider redoing the move command or reinitializing the motor.  

            Command byte array: 
            [move cmd, motor ID, steps (2), start, speed (2), CR]
            ### input: 
            - steps: number of steps to move or, if absMove is True, the final step position (must be positive). 
            - speed: (pps) motor speed
            - acceleration (optional: 0): motor start/stop acceleration steps (See the motor control documentation to see if this acceleration is supported in the firmware)
            ### return: 
            [success]
            '''
            if self.motorID is MCR_IRIS_MOTOR_ID:
                # reverse iris step direction
                if steps >= 0:
                    # move negative towards open
                    cmd = 0x62
                else:
                    # move positive towards closed
                    cmd = 0x66
                    steps = abs(steps)
            else:
                if steps >= 0:
                    # move positive towards far/wide
                    cmd = 0x66
                else:
                    # move negative towards near/tele
                    cmd = 0x62
                    steps = abs(steps)
            # maximum wait time is the full range plus the distance to the final step plus 15% extra time
            waitTime = int((steps / speed) * 1000 * 1.15)  
            
            success = self._motorMoveCommand(FWCommand=cmd, steps=steps, speed=speed, acceleration=acceleration, waitTime=waitTime)
            return success

        def _motorMoveCommand(self, FWCommand:int, steps:int, speed:int, acceleration:int=0, waitTime:int=0) -> bool:
            '''
            Format the rest of the motor move command byte string and send it.
            If the move fails, the board communication is checked (the port is reopened if needed).  If it works, an absolute
            move (0x73) is sent once more; a relative move (0x62, 0x66) is not, because it may have run although its reply was lost.
            ### input:
            - FWCommand: firmware command byte (0x62, 0x66, 0x73)
            - steps: number of steps to move or, if absMove is True, the final step position (must be positive). 
            - speed: (pps) motor speed
            - acceleration (optional: 0): motor start/stop acceleration steps 
            - waitTime (optional: 0): time to wait for move to complete (ms).  If 0, calculated from steps/speed
            ### return: 
            [success]
            '''
            steps = int(steps)
            speed = int(speed)

            cmd = bytearray(8)
            cmd[0] = FWCommand
            cmd[1] = self.motorID
            cmd[4] = 1
            cmd[7] = 0x0D
            
            # steps and speed
            # convert integers to bytes and copy
            bSteps = int(steps).to_bytes(2, 'big')
            cmd[2] = bSteps[0]
            cmd[3] = bSteps[1]
            
            bSpeed = int(speed).to_bytes(2, 'big')
            cmd[5] = bSpeed[0]
            cmd[6] = bSpeed[1]

            # send the command
            response = bytearray(12)
            response = self.com._sendCmd(cmd, waitTime)

            # a move only counts as done when the board replies exactly 74 00 0D
            success = bytes(response) == MCR_MOVE_DONE_REPLY
            if not success:
                MCRControl.log.error(f"Error: motor 0x{self.motorID:02X} move command failed (timed out or bad response)")

                # check the board is still connected and communication is possible.  
                MCRControl.log.warning('Rechecking MCR board communication...')
                boardCommunication = self.com._verifyCommunication()
                MCRControl.log.warning(f'...Communication with MCR board {"re-established" if boardCommunication else "failed"}')

                # retry only absolute moves (0x73): the board goes to the same position, so a repeat is safe.  A relative move
                # (0x62, 0x66) may have run although its reply was lost, so repeating it could move the lens twice.
                # Use the result of the check: after the port is reopened boardCommunicationState is still False (issue #5)
                if boardCommunication and FWCommand != 0x73:
                    MCRControl.log.warning(f'Relative move of motor 0x{self.motorID:02X} not repeated: it may have run although the reply was lost')
                    success = False
                elif boardCommunication:
                    # Communication re-established, retry the move command once
                    MCRControl.log.info('Retrying motor move command...')
                    response = self.com._sendCmd(cmd, waitTime)
                    success = bytes(response) == MCR_MOVE_DONE_REPLY
                    if not success:
                        MCRControl.log.error(f"Error: motor 0x{self.motorID:02X} move command failed after retry")
                        err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                else:
                    # Communication still not established
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                    success = False
            return success

        # MCRRegardLimits
        def _regardLimits(self, state:bool=True, PISide:int=1) -> bool:
            '''
            Set the regard limits flag in the board software.  
            Set the focus and zoom limit switches to true/false.  If they are set the motor will not drive
            passed the limit however there may be some cases where the motor must go past the limit to reach 
            the desired point.  The limit switch should be turned off but beware of backlash when driving past 
            the limit switch.  
            ### input: 
            - id: motor id (focus/zoom)
            - state (optional: True): set limits
            - PISide (optional: high): low (-1) or high (1) side PI step
            ### return: 
            [True] if MCR returned a valid response
            '''
            if self.motorID not in {MCR_FOCUS_MOTOR_ID, MCR_ZOOM_MOTOR_ID}:
                MCRControl.log.info('Motor has no limit switch')
                return False
            
            # read the current motor state so step and speed ranges don't have to be changed.  
            getCmd = bytearray(3)
            getCmd[0] = 0x67
            getCmd[1] = self.motorID
            getCmd[2] = 0x0D

            res = bytearray(12)
            res = self.com._sendCmd(getCmd)
            if len(res) == 0: 
                # no response from board for current state
                MCRControl.log.warning("Warning: no response from MCR board")
                if self.parent.boardCommunicationState:
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                else:
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                return False
            # exctract the proper response if the variable res includes more than one response
            for i in range(len(res)):
                if res[i] == getCmd[0]:
                    res = res[i:i+12]
                    break
            if len(res) > 12: 
                MCRControl.log.warning("Warning: MCR board response too long ({})".format(_shortText(":".join("{:02x}".format(c) for c in res))))
                if self.parent.boardCommunicationState:
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                else:
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                return False
            setCmd = bytearray(12)
            for i, b in enumerate(res):
                setCmd[i] = b
            setCmd[0] = 0x63
            setCmd[3] = 0
            setCmd[4] = 0

            if state:
                if PISide == 1:
                    # use left stop (max)
                    setCmd[3] = 1
                else:
                    # use right stop (0)
                    setCmd[4] = 1
            
            # send the modified command
            response = bytearray(12)
            response = self.com._sendCmd(setCmd)

            if response[1] != 0x00:
                MCRControl.log.error("Error: write motor configuration failed")
                if self.parent.boardCommunicationState:
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                else:
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                return False
            return True


    ###################################################################################################
    # Controller board functions
    class controllerClass():
        '''
        Board functions, available as ``MCR.MCRBoard``.

        Created by ``MCRControl()``.  Do not create it directly.  If the board did not initialize, ``MCR.MCRBoard`` is an
        ``MCRInitFailed`` object and every function returns ``ERR_NOT_INIT`` (-24).
        '''
        # initialize the control board 
        def __init__(self, parent):
            '''
            Connect the board functions to the serial port of the parent.

            Args:
                parent: The ``MCRControl`` instance.
            '''
            self.parent = parent
            self.com = parent.MCRCom(parent)

        # ----------- board information --------------------
        # get the FW revision from the board
        def readFWRevision(self) -> str:
            '''
            Read the firmware revision of the board.

            Returns:
                str: Revision, e.g. ``'5.3.1.0.0'``, or ``''`` if the board did not reply correctly.  Each part is a hexadecimal
                number, so revision 5.10.1 is ``'5.a.1.0.0'``.
            '''
            if not self.parent.boardInitialized: 
                MCRControl.log.warning(f'readFWRevision can\'t be called because board isn\'t initialized')
                return ''

            response = ""
            fw = ''
            cmd = bytearray(2)
            cmd[0] = 0x76
            cmd[1] = 0x0D
            response = self.com._sendCmd(cmd)
            if response == None or len(response) != 7 or response[0] != 0x76 or response[-1] != 0x0D:
                MCRControl.log.error("Error: No resonse received from MCR controller")
                if self.parent.boardCommunicationState:
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                else:
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
            else:
                fw = (".".join("{:x}".format(c) for c in response))
                fw = fw[3:-2]
                MCRControl.log.info(f"FW revision: {fw}")
            return fw

        # get the board SN
        def readBoardSN(self) -> str:
            '''
            Read the serial number of the board.

            Returns:
                str: Serial number, e.g. ``'055-001234'``, or ``''`` if the board did not reply correctly.
            '''
            if not self.parent.boardInitialized: 
                MCRControl.log.warning(f'readBoardSN can\'t be called because board isn\'t initialized')
                return ''

            response = ""
            cmd = bytearray(2)
            cmd[0] = 0x79
            cmd[1] = 0x0D
            response = self.com._sendCmd(cmd)
            sn = ''
            if response == None or len(response) != 8:
                MCRControl.log.error("Error: No resonse received from MCR controller")
                if self.parent.boardCommunicationState:
                    err.saveError(err.ERR_NO_COMMUNICATION, err.MOD_MCR, err.errLine())
                else:
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
            else:
                sn = f'{response[1]:02x}{response[2]:02x}'
                sn = sn[:-1]
                sn += f'-{response[-4]:02x}{response[-3]:02x}{response[-2]:02x}'
                MCRControl.log.info(f"Board serial number {sn}")
            return sn
        
        # communication path
        def setCommunicationPath(self, path:int|str) -> bool:
            '''
            Change the connection that the board uses: USB, UART or I2C.

            The board restarts (wait more than 700 ms) and the other connections are turned off.  This module only supports USB.
            After a change to UART or I2C it can't communicate with the board until the board is set back to USB by a command
            sent over UART or I2C.  See the motor driver instructions at https://theiatech.com/mcr.

            Args:
                path: ``'I2C'`` or 0, ``'USB'`` or 1, ``'UART'`` or 2.  Strings are all upper case or all lower case.

            Returns:
                bool: True if the command was sent.  The board does not confirm it.  False if the path is not valid or the board is
                not initialized.
            '''
            if not self.parent.boardInitialized: 
                MCRControl.log.warning(f'setCommunicationPath can\'t be called because board isn\'t initialized')
                return False

            newPath = 1
            if isinstance(path, str):
                if path in {'uart', 'UART'}:
                    newPath = 2
                elif path in {'i2c', 'I2C'}:
                    newPath = 0
                elif path in {'usb', 'USB'}:
                    newPath = 1
                else:
                    MCRControl.log.error(f'New comm path ({path}) not recognized.  Choose I2C, USB, or UART')
                    return False
            else:
                checkedPath = _checkInt('New comm path index', path, 0, 2)
                if checkedPath is None:
                    return False
                newPath = checkedPath

            # set the new path
            cmd = bytearray(3)
            cmd[0] = 0x6B
            cmd[1] = newPath
            cmd[2] = 0x0D
            self.com._sendCmd(cmd)
            MCRControl.log.info(f'New comm path set ({newPath})')
            return True

        
        ################### Depricated functions (moved from controllerClass to motor class in v.3.0.0) ###########
        # MCRReadConfig
        def MCRReadMotorSetup(self, id:int) -> tuple[bool, int, bool, bool, int, int, int]:
            '''
            Deprecated.  Use ``readMotorSetup()`` of the motor, e.g. ``MCR.focus.readMotorSetup()``.

            Args:
                id: 1 focus, 2 zoom, 3 iris.

            Returns:
                tuple[bool, int, bool, bool, int, int, int]: As ``motor.readMotorSetup()`` without the error value.
            '''
            MCRControl.log.warning('Depricated TheiaMCR.controllerClass.MCRReadMotorSetup, use motor.readMotorSetup instead')
            if id == MCR_FOCUS_MOTOR_ID: retVal = self.parent.focus.readMotorSetup()
            elif id == MCR_ZOOM_MOTOR_ID: retVal = self.parent.zoom.readMotorSetup()
            elif id == MCR_IRIS_MOTOR_ID: retVal = self.parent.iris.readMotorSetup()
            else: retVal = [False, -1, False, False, -1, -1, -1, -1]
            return tuple(retVal[:-1])  # return all but the last element (OK) to match the old function signature

        # MCRWriteConfig
        def MCRWriteMotorSetup(self, id:int, useLeftStop:bool, useRightStop:bool, maxSteps:int, minSpeed:int, maxSpeed:int) -> bool:
            '''
            Deprecated.  Use ``writeMotorSetup()`` of the motor, e.g. ``MCR.focus.writeMotorSetup()``.

            Args:
                id: 1 focus, 2 zoom, 3 iris.
                useLeftStop: True to use the limit stop at the wide/far end.
                useRightStop: True to use the limit stop at the tele/near end.
                maxSteps: Total number of steps.
                minSpeed: Minimum speed (pps).
                maxSpeed: Maximum speed (pps).

            Returns:
                bool: True if the board confirmed the setup.
            '''
            MCRControl.log.warning('Depricated TheiaMCR.controllerClass.MCRWriteMotorSetup, use motor.writeMotorSetup instead')
            if id == MCR_FOCUS_MOTOR_ID: retVal = self.parent.focus.writeMotorSetup(useLeftStop, useRightStop, maxSteps, minSpeed, maxSpeed)
            elif id == MCR_ZOOM_MOTOR_ID: retVal = self.parent.zoom.writeMotorSetup(useLeftStop, useRightStop, maxSteps, minSpeed, maxSpeed)
            elif id == MCR_IRIS_MOTOR_ID: retVal = self.parent.iris.writeMotorSetup(useLeftStop, useRightStop, maxSteps, minSpeed, maxSpeed)
            else: retVal = False
            return retVal

        # MCRRegardLimits
        def MCRRegardLimits(self, id:int, state:bool=True, PISide:int=1) -> bool:
            '''
            Deprecated.  Use ``setRespectLimits()`` of the motor, e.g. ``MCR.focus.setRespectLimits()``.

            Args:
                id: 1 focus, 2 zoom, 3 iris.
                state: True to stop at the PI position.
                PISide: Not used.

            Returns:
                bool: Always False.
            '''
            MCRControl.log.warning('Depricated TheiaMCR.controllerClass.MCRRegardLimits function, use motor.setRespectLimits instead')
            if id == MCR_FOCUS_MOTOR_ID: retVal = self.parent.focus.setRespectLimits(state)
            elif id == MCR_ZOOM_MOTOR_ID: retVal = self.parent.zoom.setRespectLimits(state)
            elif id == MCR_IRIS_MOTOR_ID: retVal = self.parent.iris.setRespectLimits(state)
            else: retVal = False
            return False

        # MCRMotorInit
        def MCRMotorInit(self, id:int, steps:int, pi:int, speedRange:int, DCMotorType:bool=False) -> bool:
            '''
            Deprecated internal function.  Use ``MCRControl.focusInit()``, ``zoomInit()`` or ``irisInit()``.

            Args:
                id: 1 focus, 2 zoom, 3 iris.
                steps: Total number of steps.
                pi: Step number of the PI home position.
                speedRange: Speed range number.
                DCMotorType: Not used.

            Returns:
                bool: True if the board accepted the setup.
            '''
            MCRControl.log.error('Depricated TheiaMCR.controllerClass.MCRMotorInit function, this should not be called directly')
            if id == MCR_FOCUS_MOTOR_ID: retVal = self.parent.focus._motorInit(steps, pi, speedRange)
            elif id == MCR_ZOOM_MOTOR_ID: retVal = self.parent.zoom._motorInit(steps, pi, speedRange)
            elif id == MCR_IRIS_MOTOR_ID: retVal = self.parent.iris._motorInit(steps, pi, speedRange)
            else: retVal = False
            return retVal
        
        # MCRMove
        def MCRMove(self, id:int, steps:int, speed:int, acceleration:int=0) -> bool:
            '''
            Deprecated internal function that does nothing.  Use ``moveRel()`` of the motor.

            Args:
                id: Not used.
                steps: Not used.
                speed: Not used.
                acceleration: Not used.

            Returns:
                bool: Always False.
            '''
            MCRControl.log.error('ERROR: Depricated TheiaMCR.controllerClass.MCRMove function, this should not be called directly')
            return False

        
    ######## internal use class #################################################################################################
    class MCRCom():
        '''
        Internal class that opens the serial port and sends the commands.  Not for use by the calling program.

        Attributes:
            initialized (int): 0 if the port is open, or an error code (< 0).
            serialPort (serial.Serial | None): The serial port, if it was opened by this object.
        '''
        initialized = err.ERR_NOT_INIT

        def __init__(self, parent, serialPortName:str='') -> None:
            '''
            Open the serial port, unless the parent already has an open port.

            Args:
                parent: The ``MCRControl`` instance.  All communication goes through its serial port.
                serialPortName: Serial port name.
            '''
            self.parent = parent
            self.serialPort = None
            self.serialPortException = None  # Store exception details
            self.parent.boardCommunicationState = False
            if self.parent.serialPort is None:
                try:
                    self.serialPort = serial.Serial(
                        port=serialPortName,
                        baudrate=115200,
                        bytesize=8,
                        timeout=0.1,
                        stopbits=serial.STOPBITS_ONE,
                    )
                    success = 0
                    MCRControl.log.info(f"Serial communication opened on {serialPortName} successfully")
                except serial.SerialException as e:
                    self.serialPortException = str(e)  # Store exception message
                    error_msg = str(e).lower()
                    
                    # Check for specific error conditions
                    if 'permissionerror' in error_msg or 'access is denied' in error_msg or 'in use' in error_msg or 'cannot access' in error_msg:
                        MCRControl.log.error(f"Serial port {serialPortName} is already in use by another application: {e}")
                    else:
                        MCRControl.log.error("Serial port not open {}".format(e))
                    
                    err.saveError(err.ERR_SERIAL_PORT, err.MOD_MCR, err.errLine())
                    success = err.ERR_SERIAL_PORT
                self.initialized = success

        # verify communication
        def _verifyCommunication(self) -> bool:
            ''' 
            Verify communication with the MCR board by calling the readFWRevision function and reading the result.  
            If the verification fails, try to reinitialize the serial port.
            Always refer to the parent serial port and port name to make sure it is the correct instance for the port.  
            '''
            # Send a command to read the firmware revision
            cmd = bytearray([0x76, 0x0D])
            response = self._sendCmd(cmd)

            if len(response) == 7 and response[0] == 0x76 and response[6] == 0x0D:
                MCRControl.log.info(f"MCR communication verified: {':'.join(f'{b:02x}' for b in response)}")
                return True
            
            # Attempt to reinitialize the serial port
            if self.parent.serialPort is not None:
                try:
                    self.parent.serialPort.close()
                except Exception as e:
                    MCRControl.log.error(f"Failed to close serial port: {e}")
                    return False

            # Attempt to reopen the serial port
            MCRControl.log.debug("Attempting to reinitialize serial port")
            self.parent.serialPort = None
            self.restartCom = self.parent.MCRCom(self.parent, self.parent.serialPortName)
            if self.restartCom.initialized >= 0: 
                self.parent.serialPort = self.restartCom.serialPort
                self.parent.boardCommunicationRestarts += 1
            return self.restartCom.initialized == 0

        # MCRSendCmd
        def _sendCmd(self, cmd, waitTime:int=10) -> bytearray:
            '''
            Send the command through the com port over USB connection to the board.  This function should be 
            chnged for UART or I2C communication protocol instead of USB.  
            Send the byte string to the MCR-IQ board.  
            ### input: 
            - cmd: byte string to send
            - waitTime (optional): (ms) wait before checking for a response
            ### return: 
            [return byte string from MCR] | [0x74, 0x01, 0x0D] on error (response[1] == 0x01)
            ### globals:  
            - set self.parent.boardCommunicationState to True if the serial port is open and communication is possible, False otherwise
            '''
            response = bytearray(12)
            # check if the serial port is defined
            if isinstance(self.parent.serialPort, str):
                MCRControl.log.error("Serial port not open")
                response = bytearray([0x74, 0x01, 0x0D])
                self.parent.boardCommunicationState = False
                return response

            # check if cmd is empty
            if not cmd or len(cmd) == 0:
                MCRControl.log.error("Command string is empty")
                response = bytearray([0x74, 0x01, 0x0D])
                return response
            
            # send the string
            if MCRControl.communicationDebugLevel: MCRControl.log.debug("   -> {}".format(":".join("{:02x}".format(c) for c in cmd)))
            try:
                # discard any bytes left from an earlier reply so they can't be read as the reply to this command
                self.parent.serialPort.reset_input_buffer()
                self.parent.serialPort.write(cmd)
            except (serial.SerialException, AttributeError) as e:
                MCRControl.log.error("Serial port not open ({})".format(e))
                response = bytearray([0x74, 0x01, 0x0D])
                self.parent.boardCommunicationState = False
                return response

            # wait for a response (wait first then check for the response)
            readSuccess = False
            startTime = time.time() * 1000
            while(time.time() * 1000 - waitTime < startTime): 
                # wait until finished moving (waitTime milliseconds) or until PI triggers serial port buffer response
                try:
                    if self.parent.serialPort.in_waiting > 0: 
                        break
                except serial.SerialException as e:
                    MCRControl.log.error("Serial port connection lost {}".format(e))
                    response = bytearray([0x74, 0x01, 0x0D])
                    self.parent.boardCommunicationState = False
                    return response
                time.sleep(0.1)

            # check for commands that don't generate responses, force successful response
            if cmd[0] == 0x6B:
                # set communication path
                response = bytearray([0x6B, 0x00, 0x0D])
                self.parent.boardCommunicationState = True
                return response
            ##### additional commands can be added here #####

            # read the response
            startTime = time.time() * 1000
            while (time.time() * 1000 - RESPONSE_READ_TIME < startTime): 
                # Wait until there is data waiting in the serial buffer
                try:
                    if (self.parent.serialPort.in_waiting > 0):
                        # Read the expected number of bytes for this command (pyserial waits up to the port timeout for
                        # all of them).  readline() is not used: it stops at a 0x0A data byte and leaves the rest of the
                        # reply in the buffer.  Other commands are read up to the 0x0D end byte.
                        replyLength = MCR_REPLY_LENGTHS.get(cmd[0])
                        if replyLength:
                            response = bytearray(self.parent.serialPort.read(replyLength))
                        else:
                            response = bytearray(self.parent.serialPort.read_until(b'\r'))
                        readSuccess = True
                        break
                except serial.SerialException as e:
                    MCRControl.log.error("Serial port connection lost {}".format(e))
                    response = bytearray([0x74, 0x01, 0x0D])
                    self.parent.boardCommunicationState = False
                    return response
                time.sleep(0.1)

            if not readSuccess:
                # timed out
                MCRControl.log.warning("MCR send command timed out without response")
                response = bytearray([0x74, 0x01, 0x0D])
                self.parent.boardCommunicationState = False
                return response

            # return response
            if MCRControl.communicationDebugLevel: 
                MCRControl.log.debug("  <- None") if response == None else MCRControl.log.debug("   <- {}".format(":".join("{:02x}".format(c) for c in response)))
            if response is None:
                # this is not possible
                response = bytearray([0x74, 0x01, 0x0D])
            self.parent.boardCommunicationState = True
            return response
        
if __name__ == "__main__":
    print("TheiaMCR")