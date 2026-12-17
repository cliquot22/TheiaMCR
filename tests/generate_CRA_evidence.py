"""
CRA release evidence for TheiaMCR.  Run it after the GitHub release is published and its workflows have finished
(PyPI upload approved):

    python tests/generate_CRA_evidence.py [--out <folder>]

1. Checks the GitHub token, that the GitHub release for this version (MCR_REVISION) exists, and that this copy is
   exactly the released code (at the release tag's commit, no uncommitted changes).  It stops here with a message
   if any check fails, before the tests run.
2. Runs all unit tests and writes the CRA-TR-002 test report.
3. Collects the repository controls evidence folder (CRA-GHS-..._RepoControls_<date>, collect_repo_controls.py).
4. Attaches the test report to the GitHub release, if all tests passed.

Needs a GitHub token (classic, scopes repo and read:user): see "Repository controls check (PY-09) and the GitHub
token" in README_ALL_TESTS.md.  For testing during development use run_all_tests.py instead (no files written).
"""

import argparse
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

from run_all_tests import PROJECT_ROOT, TESTS_DIR, run_all_tests, get_mcr_revision, normalize_version_for_filename

sys.path.insert(0, os.path.join(PROJECT_ROOT, '.github', 'scripts'))
import collect_repo_controls as repo_controls

REPOSITORY = 'cliquot22/TheiaMCR'


def git(*args):
    """Run a git command in the project folder and return its output."""
    return subprocess.run(['git', *args], cwd=PROJECT_ROOT, capture_output=True, text=True).stdout.strip()


def evidence_checks(gh):
    """
    Checks before the evidence run, so it stops at once instead of after the tests.
    ### return:
    [(release tag, release data) | exits with a message]
    """
    problem = repo_controls.tokenProblem(gh)
    if problem:
        sys.exit(f'The CRA evidence needs a working GitHub token.  {problem}')

    tag = normalize_version_for_filename(get_mcr_revision())            # 'v.3.5.4' -> 'v3.5.4'
    status, release = gh.get(f'/repos/{REPOSITORY}/releases/tags/{tag}')
    if status == 404:
        sys.exit(f'Release {tag} not found on GitHub.  Publish the release and approve the PyPI upload first, '
                 f'then make the evidence (README_ALL_TESTS.md, release steps).')
    if status != 200:
        sys.exit(f'Release {tag} could not be read ({status} {release.get("message")}).')

    # the evidence must come from the released code: this copy must be at the tag's commit, with no changes
    _, ref = gh.get(f'/repos/{REPOSITORY}/git/ref/tags/{tag}')
    tagCommit = ref['object']['sha']
    if ref['object']['type'] == 'tag':                                  # annotated tag: follow it to the commit
        tagCommit = gh.get(f'/repos/{REPOSITORY}/git/tags/{tagCommit}')[1]['object']['sha']
    head = git('rev-parse', 'HEAD')
    if head != tagCommit:
        sys.exit(f'This copy is at commit {head[:7]}, but release {tag} is commit {tagCommit[:7]}.  '
                 f'Check out the released code first: git fetch --tags, then git checkout {tag}')
    changes = git('status', '--porcelain')
    if changes:
        sys.exit(f'This copy has uncommitted changes, so it is not exactly the released code:\n{changes}\n'
                 f'Commit or stash them first.')
    return tag, release


def attach_to_release(gh, release, path):
    """Attach the file to the GitHub release (replacing a file with the same name).  Return True if it worked."""
    name = os.path.basename(path)
    headers = {'Authorization': f'Bearer {gh.token}', 'Accept': 'application/vnd.github+json',
               'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'TheiaMCR-evidence'}
    try:
        for asset in release.get('assets', []):
            if asset['name'] == name:
                urllib.request.urlopen(urllib.request.Request(asset['url'], method='DELETE', headers=headers), timeout=30)
        uploadUrl = release['upload_url'].split('{')[0] + '?name=' + urllib.parse.quote(name)
        with open(path, 'rb') as f:
            data = f.read()
        request = urllib.request.Request(uploadUrl, data=data, method='POST',
                                         headers={**headers, 'Content-Type': 'text/markdown'})
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status == 201
    except urllib.error.HTTPError as e:
        print(f'Could not attach {name} to the release ({e.code} {e.reason})')
        return False


def generate_evidence(outDir):
    """Checks, unit tests, test report, repository controls, and the test report attached to the release."""
    gh = repo_controls.GitHub(repo_controls.findToken())
    tag, release = evidence_checks(gh)
    print(f'CRA evidence for release {tag}: token OK, release found, this copy is the released code.\n')

    testResult, report = run_all_tests(writeReport=True, outDir=outDir)

    print('\n' + '='*70 + '\nREPOSITORY CONTROLS\n' + '='*70)
    controls = repo_controls.checkRepository(gh, REPOSITORY, tag, outDir)

    attached = False
    if testResult == 0:
        attached = attach_to_release(gh, release, report)
        print(f'Test report {"attached to" if attached else "NOT attached to"} release {tag}: {release["html_url"]}')
    else:
        print(f'Some tests failed: the test report was not attached to release {tag}.')

    print('='*70 + '\nCRA EVIDENCE SUMMARY\n' + '='*70)
    print(f'Unit tests          : {"PASS" if testResult == 0 else "FAIL"} ({report})')
    print(f'Repository controls : {controls} (SUMMARY.md in the CRA-GHS folder in {outDir})')
    print(f'Report on release   : {"yes" if attached else "no"}')
    if controls == 'INCOMPLETE':
        print('Still needed: the manual items in the repository controls SUMMARY.md (e.g. the PyPI 2FA screenshot).')
    return 0 if testResult == 0 and controls != 'FAIL' and attached else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', default=TESTS_DIR, help='folder for the evidence files (default: the tests folder)')
    args = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):              # the reports have non-ASCII characters (Windows console)
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    return generate_evidence(os.path.abspath(args.out))


if __name__ == '__main__':
    sys.exit(main())
