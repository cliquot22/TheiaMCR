# Rotating log file handler for Python logging
# This class creates a rotating log file handler that alternates between two log files.
# Mark Peterson (c) 2025

# Program revisions
# v.1.0.1 250319 existing log files can be appended, not overwritten
# v.1.0.0 250311

import logging
import os
import errno

# messages about the log files themselves (a separate logger so they never go back into the log file handler)
_log = logging.getLogger(__name__)

class rotatingLogFiles(logging.Handler):
    '''
    Logging handler that alternates between two log files.

    When one file reaches the maximum number of lines the other file is used.  Existing files are continued.

    Example::

        log = logging.getLogger(__name__)
        handler = rotatingLogFiles(log)     # adds itself to the logger
        log.info('message')
        handler.close()                     # close the file and remove the handler

    Attributes:
        filenames: The two log file paths.
        maxLogFileLines (int): Maximum number of lines in each file.
    '''
    revision = 'v.1.0.1'
    
    def __init__(self, logger, nameKey:str='', maxLines:int=10000):
        '''
        Open the first log file and add this handler to the logger.  The logger level is set to DEBUG.

        Args:
            logger: The logger to add this handler to.
            nameKey: Text used in the file names ``logA-<nameKey>.txt`` and ``logB-<nameKey>.txt``.
            maxLines: Maximum number of lines in each file.
        '''
        super().__init__()
        self.logger = logger
        formatter = logging.Formatter('%(asctime)s.%(msecs)03d,%(levelname)-7s,%(lineno)-5d,%(module)-10s,%(message)s','%y%m%d,%H:%M:%S')
        self.setFormatter(formatter) 
        self.logger.setLevel(logging.DEBUG)
        self.logger.addHandler(self)

        self.filenames = self.createLogFilenames(nameKey)
        # check for errors in file creation
        if self.filenames == [None, None]:
            ################ do something
            pass

        self.maxLogFileLines = maxLines
        self.currentLogFileNum = 0  # 0 or 1, indicating which file is active
        self.currentLogFileLine = 0
        self.fileHandle = None

        # open the first log file
        self.fileHandle, self.currentLogFileLine = self.openLogFile(self.filenames[0])
        if self.currentLogFileLine >= self.maxLogFileLines:
            self.fileHandle, self.currentLogFileLine = self.rotate()
                
        self.fileHandle.write('---------- module startup ----------------\n')

    def emit(self, record:str):
        '''
        Write a log record to the current file, and change to the other file if it is full.

        Args:
            record: The log record.
        '''
        # check if the log file is available
        if self.fileHandle is None:
            return 
        # write into the log file
        try:
            msg = self.format(record)
            self.fileHandle.write(msg + '\n')
            self.currentLogFileLine += 1
            if self.currentLogFileLine >= self.maxLogFileLines:
                self.fileHandle, self.currentLogFileLine = self.rotate()
        except Exception:
            self.handleError(record)
        return

    # Find file paths based on development or deployment.  
    def createLogFilenames(self, nameKey:str='') -> list[str]:
        '''
        Create the log folder and the names of the two log files.

        The folder is ``%LOCALAPPDATA%\\TheiaMCR\\log`` in Windows and ``~/.local/share/TheiaMCR/log`` in other systems.

        Args:
            nameKey: Text used in the file names.  Only the part after the last slash is used.

        Returns:
            The two file paths, or ``[None, None]`` if the folder could not be created.
        '''
        if os.name == 'nt':  # Windows
            appDataPath = os.getenv('LOCALAPPDATA')
            if appDataPath is None:
                # Handle the case where LOCALAPPDATA is not set (rare)
                _log.warning('LOCALAPPDATA environment variable not set. Using the current directory for the log files.')
                appDataPath = os.getcwd() #use current directory if no env variable
            basePath = os.path.join(appDataPath, 'TheiaMCR', 'log')
        else:  # Linux, macOS, etc.
            appDataPath = os.path.expanduser('~/.local/share')
            basePath = os.path.join(appDataPath, 'TheiaMCR', 'log')

        try:
            # Create the "TheiaMCR" and "log" directories if they don't exist
            os.makedirs(basePath, exist_ok=True) # use makedirs to create both folders in one call, and exist_ok to prevent errors if they already exist.
        except OSError as e:
            if e.errno == errno.EACCES:
                # Permission error for creating the folder
                _log.warning(f'Permission error creating the log folder ({e.strerror})')
                _log.debug(f'Log folder error: {e}')
                return [None, None]
            else:
                # other OS error
                _log.warning(f'Error creating the log folder ({e.strerror})')
                _log.debug(f'Log folder error: {e}')
                return [None, None]

        nameKey = nameKey.strip('\\/').split('\\')[-1].split('/')[-1]
        # create the rotating log file names
        logA = os.path.join(basePath, f"logA-{nameKey}.txt")
        logB = os.path.join(basePath, f"logB-{nameKey}.txt")
        return logA, logB

    def rotate(self):
        '''
        Change to the other log file, and clear it if it is full.

        Returns:
            The open file and its number of lines.
        '''
        self.currentLogFileNum = 1 - self.currentLogFileNum
        handle, length = self.openLogFile(self.filenames[self.currentLogFileNum])
        if length >= self.maxLogFileLines:
            # reset the file
            open(self.filenames[self.currentLogFileNum], 'w').close()
            length = 0
        return handle, length

    def openLogFile(self, filename:str):
        '''
        Open a log file, and create it if it does not exist.

        Args:
            filename: Path of the file.

        Returns:
            The open file and its number of lines, or ``(None, -1)`` if the file can't be read or deleted.
        '''
        # Check if file exists
        if not os.path.exists(filename):
            # Create a new file
            open(filename, 'w').close()
            handle = open(filename, 'w')
            return handle, 0
        
        # open an existing file and check the length
        logLength = 0
        try:
            with open(filename, 'r') as file:
                logLength = len(file.readlines())
        except Exception as e:
            # not able to open (corrupted file?),  delete the log file
            try:
                os.remove(filename)
                logLength = 0
            except Exception as delete_error:
                _log.warning(f'Error deleting log file {os.path.basename(filename)} ({type(delete_error).__name__})')
                _log.debug(f'Log file delete error: {delete_error}')
                return None, -1

        handle = open(filename, 'a')
        return handle, logLength
    
    def close(self):
        '''Close the log file and remove this handler from the logger.'''
        self.acquire()
        try:
            if self.fileHandle:
                self.fileHandle.close()
            self.fileHandle = None
            self.logger.removeHandler(self)
        finally:
            self.release()
        logging.Handler.close(self)


###################################################
### Demonstration of the class functions ##########
###################################################
if __name__ == "__main__":
    # logging setup
    log = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO, format='%(levelname)-7s ln:%(lineno)-4d %(module)-18s  %(message)s')
    
    log.info('Started console logging')
    handler = rotatingLogFiles(log, maxLines=10) #example with 10 lines

    for i in range(12):
        log.info(f"Log entry {i}")
    handler.close()

    log.info('Back to console logging.  Check the log files in the log folder to see a maximum of 10 lines.')
