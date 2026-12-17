from inspect import currentframe
import logging

# log to this module's logger (not the root logger, so the calling program's logging setup is not changed)
_log = logging.getLogger(__name__)
# global
# store the error here that ends the program.  Read it out for display to the user.  
finalError = []
MAX_ERRORS = 100                    # maximum number of errors kept in finalError, the oldest are removed

# common error codes
# error formatted lists are of the form [err code, module, line]

# error codes
ERR_OK = 0                          # OK, no error
ERR_BAD_MOVE = -62                  # MCR move returned unsuccessful
ERR_SERIAL_PORT = -64               # serial port not open
ERR_RANGE = -69                     # input parameter out of range
ERR_NOT_INIT = -24                  # Not initialized
ERR_NO_COMMUNICATION = -31          # no communication/ response from MCR board
ERR_MOVE_TIMEOUT = -32              # no response before timeout
ERR_DEPRICATED = -72                # depricated function
ERR_NOT_SUPPORTED = -73             # function not supported (i.e. for this motor)

# modules
MOD_MCR = 8                         # MCRControl

# save the error in global variables
def saveError(errNum:int, modNum:int, lineNum:int):
    '''
    Add an error to the error list ``finalError`` and log it.

    The list keeps the last ``MAX_ERRORS`` (100) errors.  The oldest error is removed when it is full.

    Args:
        errNum: Error code (``ERR_...``).
        modNum: Number of the module that generated the error (``MOD_...``).
        lineNum: Line number in the module.
    '''
    global finalError
    _log.error(f'ERROR: {errNum} {decipher(errNum)} in module {module(modNum)}, ln {lineNum}')
    finalError.append([errNum, modNum, lineNum])
    del finalError[:-MAX_ERRORS]

# clear the error list
def clearErrorList():
    '''
    Clear the error list.

    ``finalError`` is replaced by a new list, so read it as ``TheiaMCR.errList.finalError``.  The copy
    ``TheiaMCR.finalError`` still refers to the old list.
    '''
    global finalError
    finalError = []

# print the error list to the active log
def printErrorListToLog():
    '''Log every error in the error list to the ``TheiaMCR.errList`` logger.'''
    for error in finalError:
        _log.error(f'  {error[0]} {decipher(error[0])}, module {module(error[1])}, line {error[2]}')
    
# decipher
def decipher(errNum):
    '''
    Get the description of an error code.

    Args:
        errNum: Error code (``ERR_...``), or an entry of ``finalError``.

    Returns:
        str: Description of the error.

    Raises:
        KeyError: If the number is not an error code.
    '''
    if isinstance(errNum, list):
        errNum = errNum[0]
    
    errorList = {
        # error codes
        ERR_OK: 'No error',
        ERR_BAD_MOVE: 'MCR move returned unsuccessful', 
        ERR_SERIAL_PORT: 'serial port not open', 
        ERR_RANGE: 'input parameter out of range', 
        ERR_NOT_INIT: 'Not initialized', 
        ERR_NO_COMMUNICATION: 'no communication/ response from MCR board', 
        ERR_MOVE_TIMEOUT: 'no response before timeout',
        ERR_DEPRICATED: 'depricated function',
        ERR_NOT_SUPPORTED: 'function not supported (i.e. for this motor)'
    }
    return errorList[errNum]


# decipher module generating error code
def module(modNum):
    '''
    Get the name of the module that generated an error.

    Args:
        modNum: Module number (``MOD_...``), or an entry of ``finalError``.

    Returns:
        str: Module name.

    Raises:
        KeyError: If the number is not a module number.
    '''
    if isinstance(modNum, list):
        modNum = modNum[1]
    modList = { 
        MOD_MCR: 'MCRControl.py'
    }
    return modList[modNum]

# get line number from the code when generating an error code
def errLine():
    '''
    Get the line number of the calling code, to save it with an error.

    Returns:
        int: Line number.
    '''
    global finalErrorLine
    cf = currentframe()
    finalErrorLine = cf.f_back.f_lineno
    return finalErrorLine