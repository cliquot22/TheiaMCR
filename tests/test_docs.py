"""
Documentation tests: docs/ must match the module.

- every ```python example in docs/ and README.md runs against the simulated board without an exception or a saved error
- every signature block (marked <!-- signature --> on the line before) has the parameters and defaults of the module
- every public function and class has a docstring that describes its parameters, and is in the API reference
- links between the pages, and to headings, work

Runs with run_all_tests.py, or on its own:  python -m pytest tests/test_docs.py
"""

import ast
import contextlib
import inspect
import io
import logging
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mock_mcr_board import FakeMCRBoard, closeMCR, createMCR
import TheiaMCR as mcr

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
PAGES = [ROOT / 'README.md'] + sorted(DOCS.rglob('*.md'))
API_PAGE = DOCS / 'reference' / 'python-api.md'
SIGNATURE_MARK = '<!-- signature -->'
REPO_URL = 'https://github.com/cliquot22/TheiaMCR/blob/main/'

# class or module: the functions that are documented for it
CONTAINERS = [mcr.MCRControl, mcr.MCRControl.motor, mcr.MCRControl.controllerClass, mcr.MCRControl.MCRCom,
              sys.modules['TheiaMCR.TheiaMCR'].MCRInitFailed, mcr.rotatingLogFiles,
              sys.modules['TheiaMCR.TheiaMCR'], mcr.errList, sys.modules['TheiaMCR.rotatingLogFiles']]


def codeBlocks(page):
    """Yield (language, first line number, code, is signature) for each fenced block."""
    lines = page.read_text(encoding='utf-8').splitlines()
    i = 0
    while i < len(lines):
        match = re.match(r'^```(\w+)\s*$', lines[i])
        if not match:
            i += 1
            continue
        end = lines.index('```', i + 1)
        yield match.group(1), i + 2, '\n'.join(lines[i + 1:end]) + '\n', i > 0 and lines[i - 1].strip() == SIGNATURE_MARK
        i = end + 1


def withoutCode(page):
    return re.sub(r'^```.*?^```$', '', page.read_text(encoding='utf-8'), flags=re.M | re.S)


def anchors(page):
    """The ids GitHub gives to the headings."""
    ids = set()
    for heading in re.findall(r'^#+ (.+)$', withoutCode(page), flags=re.M):
        ids.add(re.sub(r'[^\w\- ]', '', heading.strip().lower()).replace(' ', '-'))
    return ids


def ownPublicNames(container):
    """Yield (name, function or class) defined in the class or module itself."""
    moduleName = container.__name__ if inspect.ismodule(container) else container.__module__
    for name, obj in vars(container).items():
        if not name.startswith('_') and (inspect.isfunction(obj) or inspect.isclass(obj)) and obj.__module__ == moduleName:
            yield name, obj


class TestDocs(unittest.TestCase):

    def setUp(self):
        # the examples change the module logger and can write log files: use a temporary folder and restore the logger
        self.tempDir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempDir.cleanup)
        errLog = logging.getLogger('TheiaMCR.errList')
        for logger in (mcr.log, errLog):
            self.addCleanup(self._restoreLogger, logger, logger.level, logger.propagate, list(logger.handlers))
        self.addCleanup(setattr, mcr.MCRControl, 'communicationDebugLevel', mcr.MCRControl.communicationDebugLevel)
        self.addCleanup(mcr.clearErrorList)

    @staticmethod
    def _restoreLogger(logger, level, propagate, handlers):
        logger.setLevel(level)
        logger.propagate = propagate
        logger.handlers[:] = handlers

    def _runExample(self, code, name):
        mcr.clearErrorList()
        namespace = {'__name__': 'docs_example'}
        MCR = None
        output = io.StringIO()
        env = {'LOCALAPPDATA': self.tempDir.name, 'HOME': self.tempDir.name}
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), patch('time.sleep'), \
                patch.dict(os.environ, env), patch('serial.Serial', side_effect=lambda **kwargs: FakeMCRBoard()):
            try:
                if 'MCRControl(' not in code:
                    MCR, _ = createMCR()
                    MCR.focusInit(8390, 7959)
                    MCR.zoomInit(3227, 3119)
                    MCR.irisInit(75)
                    MCR.IRCInit()
                    namespace.update(MCR=MCR, TheiaMCR=mcr)
                exec(compile(code, name, 'exec'), namespace)
                errors = list(mcr.errList.finalError)
            finally:
                if MCR is not None:
                    closeMCR(MCR)
                for openMCR in list(mcr.MCRControl._instances.values()):
                    closeMCR(openMCR)
        self.assertEqual(errors, [], f'the example caused errors:\n{output.getvalue()}')

    def test_examples_run(self):
        count = 0
        for page in PAGES:
            for language, line, code, isSignature in codeBlocks(page):
                if language != 'python' or isSignature:
                    continue
                count += 1
                name = f'{page.relative_to(ROOT).as_posix()}:{line}'
                with self.subTest(example=name):
                    self._runExample(code, name)
        self.assertGreater(count, 20, 'the examples were not found')

    def test_signatures_match(self):
        functions = {'MCRControl': mcr.MCRControl.__init__}
        for container in (mcr.MCRControl, mcr.MCRControl.motor, mcr.MCRControl.controllerClass):
            functions.update((n, f) for n, f in ownPublicNames(container) if inspect.isfunction(f))
        count = 0
        for page in PAGES:
            for language, line, code, isSignature in codeBlocks(page):
                if not isSignature:
                    continue
                for statement in ast.parse(re.sub(r'^(.+)$', r'def \1: ...', code, flags=re.M)).body:
                    count += 1
                    with self.subTest(signature=f'{page.name}:{line} {statement.name}'):
                        args = statement.args
                        names = [a.arg for a in args.args]
                        defaults = [inspect.Parameter.empty] * (len(names) - len(args.defaults)) + [ast.literal_eval(d) for d in args.defaults]
                        actual = list(inspect.signature(functions[statement.name]).parameters.values())[1:]    # without self
                        self.assertEqual(list(zip(names, defaults)), [(p.name, p.default) for p in actual])
        self.assertGreater(count, 15, 'the signatures were not found')

    def test_docstrings_complete(self):
        for container in CONTAINERS:
            for name, obj in ownPublicNames(container):
                with self.subTest(name=f'{container.__name__}.{name}'):
                    self.assertTrue(inspect.getdoc(obj), 'no docstring')
                    function = obj.__init__ if inspect.isclass(obj) else obj
                    if not inspect.isfunction(function):
                        continue
                    doc = inspect.getdoc(function) or ''
                    for parameter in inspect.signature(function).parameters:
                        if parameter != 'self':
                            self.assertRegex(doc, rf'(?m)^    {parameter}: ', 'parameter not described')

    def test_reference_complete(self):
        text = API_PAGE.read_text(encoding='utf-8')
        for container in (mcr.MCRControl, mcr.MCRControl.motor, mcr.MCRControl.controllerClass, mcr.errList,
                          sys.modules['TheiaMCR.TheiaMCR']):
            for name, obj in ownPublicNames(container):
                if name in ('motor', 'controllerClass', 'MCRCom'):      # documented as the objects MCR.focus, MCR.MCRBoard...
                    continue
                with self.subTest(name=name):
                    self.assertRegex(text, rf'\b{name}\b')
        for name in (n for n in vars(mcr.errList) if n.startswith('ERR_')):
            with self.subTest(name=name):
                self.assertIn(f'| `{name}` | {getattr(mcr.errList, name)} |', text)

    def test_links(self):
        wikiPages = sorted((ROOT / 'wiki').glob('*.md'))
        for page in PAGES + wikiPages:
            for target in re.findall(r'\]\(([^)\s]+)\)', withoutCode(page)):
                if target.startswith(REPO_URL):
                    path, _, anchor = target[len(REPO_URL):].partition('#')
                    linked = ROOT / path
                elif re.match(r'\w+:', target) or page in wikiPages:
                    continue        # other websites, and links between wiki pages
                else:
                    path, _, anchor = target.partition('#')
                    linked = (page.parent / path).resolve() if path else page
                with self.subTest(page=page.name, link=target):
                    self.assertTrue(linked.exists(), 'file not found')
                    if anchor:
                        self.assertIn(anchor, anchors(linked))


if __name__ == '__main__':
    unittest.main()
