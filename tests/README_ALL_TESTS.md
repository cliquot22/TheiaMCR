# TheiaMCR Unit Tests — Running the Full Suite

This file covers the full unit test suite: how to run it, where the results go, what to check when a test fails,
and how to keep the CRA documents up to date after a run.

For the `_sendCmd()` fuzz tests only, see:
- [README_FUZZ_TESTS.md](README_FUZZ_TESTS.md) — what the fuzz tests cover and how to interpret them
- [QUICK_REFERENCE.md](QUICK_REFERENCE.md) — commands for running individual fuzz tests

## Requirements

- Python 3.10 or newer
- pyserial (`pip install pyserial`)
- No MCR board is needed.  All tests replace the serial port with a simulated board, so the results are the same
  whether or not a board is connected.

## Running the tests

### Full suite (testing)
From the project root:
```bash
python tests/run_all_tests.py
```
The runner finds every `test_*.py` file in `tests/`, runs it and prints a summary.  It writes no files: the CRA
test report is made after the release with `generate_CRA_evidence.py` (next section).  It always tests the
TheiaMCR code in this repository, even if a different TheiaMCR version is installed with pip.  It returns exit
code 0 if all tests pass and 1 if any fail.

### CRA evidence after a release: generate_CRA_evidence.py
Run it once per release, after the release is published and its workflows have finished (release step 8):
```bash
python tests/generate_CRA_evidence.py --out "<evidence folder>"
```
1. **Checks first,** and stops with a message (before the tests run) if one fails:
   - the GitHub token works (see [Repository controls check](#repository-controls-check-py-09-and-the-github-token));
   - the GitHub release for this version (`MCR_REVISION`, e.g. `v.3.5.4` → release `v3.5.4`) exists;
   - this copy is exactly the released code: at the release tag's commit, with no uncommitted changes.
     Check it out first with `git fetch --tags` and `git checkout v3.5.4`, and go back with `git checkout main`.
2. **Runs all unit tests** and writes the test report `CRA-TR-002_TheiaMCR_<version>_UnitTests_<date>.md`.
3. **Collects the repository controls** folder `CRA-GHS-002_TheiaMCR_<release>_RepoControls_<date>`
   (`collect_repo_controls.py` for TheiaMCR).
4. **Attaches the test report to the GitHub release,** only if all tests passed (the release is public).

Both files go into the `--out` folder (default: `tests/`, where `.gitignore` keeps them out of the repository).
Give the CRA technical file evidence folder as `--out` so they are archived directly.  The script ends with a
summary; it returns exit code 0 only if all tests passed, the repository controls have no FAIL and the report was
attached.  The PyPI 2FA screenshot is still collected by hand (the repository controls summary lists it).

### One test file
```bash
cd tests
python -m unittest test_input_validation -v
```

### One test
```bash
cd tests
python -m unittest test_robustness.TestDisconnect.test_unplug_during_command -v
```

### Hardware checks (real board)
The unit tests never use a real board.  Scripts named `HW_test_*.py` in `tests/` run against a connected MCR board
and lens, so they are not part of the suite: `run_all_tests.py` and unittest discovery only run files starting with
`test_`, and pytest only files starting with `test_` or ending in `_test.py`.  Keep the `HW_` prefix for any new
hardware script, or the unit test run would try to open the port.
Connect the board and run them from the project folder.  `HW_test_moveAbs_limits.py` uses the `PORT` set at the top
of the script; `HW_test_full_board.py` takes `--port` and `--lens` (see `--help`).

| Script | What it checks | Lens |
|---|---|---|
| `HW_test_moveAbs_limits.py` | `moveAbs()` with the PI limit on and off, and past the PI (GitHub #5); every move should return OK without a timeout.  The lens moves; the file header lists what each move should look like. | TL1250 (focus) |
| `HW_test_full_board.py` | The whole module on a real board, on Windows or Linux: the serial ports and (Linux) port permission; connecting; the board's raw firmware and serial number replies; a second program opening the port; motor init and the setup stored on the board; moves on every motor with the time each takes; the PI limit; the lowest and highest speed; the IR filter; the communication check; unplugging and reconnecting the USB cable (asked); close and reopen.  Prints PASS, FAIL, INFO, MANUAL or SKIP for each check.  `--no-prompt` asks nothing and skips the unplug test.  The results are saved as `CRA-TR-002_TheiaMCR_<version>_HWTest_<OS>_<date>.md` in `tests/`: automatically when all checks pass; when a check fails it asks whether to save them (with `--no-prompt` they are saved). | TL1250 or TL410 (`--lens`) |

Run them before a release that changes motor moves, the PI limit or the board communication, on each operating system
customers use (Windows, Linux).  On Linux the port is usually `/dev/ttyUSB0` or `/dev/ttyACM0`.

#### Running the hardware tests on a Linux machine over SSH
The board is plugged into the Linux machine; the commands below are typed in the SSH terminal (for example the VS Code
terminal connected with `ssh user@linuxhost`).  The repository is public, so it can be cloned without a login.

1. **Clone the code to test** into its own folder (here `TheiaMCR_test_hw`; it must not exist yet, or be empty).  Use
   `--branch main` for a release, or the branch of a pull request to test that pull request (shown at the top of the
   pull request page, e.g. `claude/hw-full-board-test`):
   ```bash
   git clone --branch main https://github.com/cliquot22/TheiaMCR.git TheiaMCR_test_hw
   cd TheiaMCR_test_hw
   ```
2. **Check that it is the right code:**
   ```bash
   git branch --show-current     # the branch you cloned
   git log --oneline -1          # must match the newest commit on GitHub (branch page, or the pull request's Commits tab)
   ```
   If the branch changes on GitHub later, run `git pull` in this folder to get the update.
3. **Set up Python** (3.10 or later; TheiaMCR only needs pyserial).  If `venv` is missing on Debian or Ubuntu, install
   it with `sudo apt install python3-venv`:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install pyserial
   ```
4. **Find the port and check the permission:**
   ```bash
   ls /dev/ttyUSB* /dev/ttyACM*
   groups                        # must include 'dialout'
   ```
   If `dialout` is missing, run `sudo usermod -aG dialout $USER`, then log out of SSH and log in again.
5. **Run the test** (in a new SSH session, run `source .venv/bin/activate` again first):
   ```bash
   python tests/HW_test_full_board.py --port /dev/ttyUSB0 --lens TL1250
   ```
   The questions work over SSH.  The unplug test needs someone at the Linux machine to unplug and replug the cable;
   otherwise add `--no-prompt`.  The report is saved in `tests/` in the clone (asked first if a check failed), e.g.
   `TheiaMCR_test_hw/tests/CRA-TR-002_TheiaMCR_v3.5.4_HWTest_Linux_<date>.md`.

**Copying the report back to Windows.**  `scp` comes with Windows 10 and 11.  Open a **local** PowerShell (not the
SSH session) and copy the file to where you keep it, e.g. the CRA evidence folder (the path in quotes because of the
spaces):
```powershell
scp "user@linuxhost:TheiaMCR_test_hw/tests/CRA-TR-002_*_HWTest_Linux_*.md" "<evidence folder>"
```
Use the same `user@linuxhost` as for `ssh`; the path after the `:` starts in the Linux user's home folder.  It asks for
the Linux password unless you log in with an SSH key.  To check the file name first, run `ls TheiaMCR_test_hw/tests/*HWTest*`
in the SSH session.

When you no longer need the clone, delete it on the Linux machine with `rm -rf ~/TheiaMCR_test_hw`.

### Test of the security report workflow script (cra-evidence-report.html)
Not the unit test report: `cra-evidence-report.html` is the security report (CodeQL, Dependabot and secret-scanning
alerts, SBOM) that the `cra-security-report` GitHub workflow makes with `.github/scripts/generate_cra_report.py`
when a release is published (release step 7).  That script has its own test, which is not part of this suite
because it tests the release tooling, not the module.  Run it only after changing `generate_cra_report.py`:
```bash
python .github/tests/test_cra_report_script.py
```
The unit test report (CRA-TR-002) is made by `generate_CRA_evidence.py` (above).

### Repository controls check (PY-09) and the GitHub token
`collect_repo_controls.py` reads the repository settings from GitHub (branch rules, release runs, 2FA,
collaborators, workflow token permissions, secret names, pinned actions) and saves them as evidence.  Run it once
per release, after the release workflows have finished.  For TheiaMCR, `generate_CRA_evidence.py` runs it for you.
To run it on its own, or for all three repositories at once:
```bash
python .github/scripts/collect_repo_controls.py --repo cliquot22/TheiaMCR --repo cliquot22/TheiaMCR_C --repo cliquot22/lensIQ --out "<evidence folder>"
```
It creates one `CRA-GHS-00x_<repository>_<release>_RepoControls_<date>` folder per repository with a `SUMMARY.md`,
e.g. `CRA-GHS-002_TheiaMCR_v3.5.3_RepoControls_2026-12-10`.  The release is the `--tag` given, or the latest release.
Keep these folders in the CRA technical file, not in the repository (`.gitignore` excludes them).

**When the token is needed.**  Only for this script and `generate_CRA_evidence.py`, which uses it.  Being logged in to the GitHub website does not help: a
script in a terminal connects to GitHub's API separately from the browser and needs its own credential.  Without
a token the public checks still run, but 2FA, collaborators, workflow token permissions, secrets and the actions
policy are marked NOT RUN.  The token is **not** needed to run the unit tests, push with git (git has its own
saved login), create a release, or run `verify_pypi_integrity.py`; the GitHub workflows get their own token
automatically.

**Creating the token** (a classic personal access token, valid for 30 days):
1. On GitHub: profile picture → *Settings* → *Developer settings* → *Personal access tokens* → *Tokens (classic)*
   → *Generate new token* → *Generate new token (classic)*.
2. *Note*: e.g. `CRA repo controls`.  *Expiration*: *30 days*.
3. Scopes:
   - `repo`: read the repository settings, rules, collaborators and secret names.
   - `workflow`: lets the token change workflow files.  The script does not need it; only tick it if you also
     use the token to push workflow changes.
   - `read:org` (under `admin:org`): needed if you store the token in the GitHub CLI (`gh auth login`).
   - `read:user` (under `user`): read the account's 2FA status.
4. *Generate token*, and copy the token straight away: GitHub shows it only once.

The token is a password: never put it in a script, a file in the repository, or a chat.  If it is exposed,
delete it on the same GitHub page.  After 30 days it stops working; create a new one for the next release.

**Using the token.**  Either paste it each time you run the script, in the same PowerShell window:
```powershell
$s = Read-Host "GitHub token" -AsSecureString
$env:GH_TOKEN = [Net.NetworkCredential]::new('', $s).Password
python .github/scripts/collect_repo_controls.py --repo cliquot22/TheiaMCR --repo cliquot22/TheiaMCR_C --repo cliquot22/lensIQ --out "<evidence folder>"
Remove-Item Env:GH_TOKEN
```
(`Read-Host -AsSecureString` hides the token and keeps it out of the PowerShell history; the variable only exists
in that window.)  Or store it once in the GitHub CLI (https://cli.github.com): run `gh auth login`, choose
*GitHub.com* → *Paste an authentication token*, and paste it.  The CLI keeps it in Windows Credential Manager and
the script finds it automatically until it expires.  If you logged in to the GitHub CLI through the browser
instead, add the scope the 2FA check needs once with `gh auth refresh -h github.com -s read:user`.  A token in
`GH_TOKEN` is always used before the CLI login.

**Reading the result.**  `SUMMARY.md` ends with the overall result and a "Still needed" list.  The PyPI 2FA
check is always MANUAL (PyPI has no API for it), so the overall result is INCOMPLETE until you add a screenshot
of https://pypi.org/manage/account/two-factor/ to the evidence folder; with all other checks PASS, SW-09 then passes.

## What the suite covers

| File | Tests | What it checks | CRA-RA-002 test |
|------|-------|----------------|-----------------|
| `test_fuzz_sendCmd.py` | 25 | `_sendCmd()` with malformed, oversized, empty and random commands and replies; serial port exceptions; timeouts | PY-03 |
| `test_error_handling.py` | 24 | Error replies from the board are passed up correctly; valid firmware/serial number parsing; serial exceptions during a move | PY-03, PY-10 |
| `test_input_validation.py` | 28 | Every public function called with min, max, out-of-range, NaN, infinity, None, string and bool arguments; invalid values return the documented error and nothing is sent to the board | PY-01, PY-02 |
| `test_no_unintended_motion.py` | 13 | No motor move command on import, on `MCRControl()` creation, on motor init without homing, on `close()`, or on error paths; only the firmware-version request is sent before the board is identified; no reply, a different device, a wrong-format reply or firmware older than 5 leaves the module not initialized without an exception, and nothing more is sent | PY-11, PY-16 (cases a and b) |
| `test_robustness.py` | 9 | Rapid repeated calls, memory growth, board not replying, USB cable unplugged between and during commands, recovery after reconnect | PY-10 |
| `test_logging.py` | 16 | Connect, disconnect, close and rejected-command events are logged at the expected level; handlers are added only to the module's own logger, never to the root logger; no user name or home folder in messages at INFO and above; log folder and log file errors use logging, not `print()`, and show no path above DEBUG; long values are shortened; board command bytes not logged by default | PY-13 (with the review record) |
| `test_homing_speed.py` | 5 | Homing (init and `home()`) uses `homingSpeed`, the default speed is used if it is not given, and moves after homing use the normal motor speed | none (function) |
| `test_backlash_and_error_list.py` | 8 | `moveRel()` backlash correction with the PI at the high or low end and the PI limit on or off, and never past the limit; the error list keeps the last 100 errors | none (function) |
| `test_issue5_limits_and_retry.py` | 10 | GitHub #5: `moveAbs()` and `home()` turn the PI limit on for the 0x73 move (also after `setRespectLimits(False)` and for targets past the PI); a failed absolute move is retried after the port is reopened, a relative move is never repeated; motor init turns the limit on again; the default `homingSpeed=-1` logs a warning and uses the default speed | PY-11 (defined state) |
| `test_move_reply.py` | 5 | A move only counts as done when the board replies exactly `74 00 0D`; an echoed command byte, an error or other status, or a reply of the wrong length is a failed move (step count unchanged; an absolute move is retried once, a relative move is not) | PY-03 |
| `test_reply_length.py` | 8 | Each reply is read by its expected length, so a `0x0A` or `0x0D` data byte (e.g. the iris and IRC minimum speed of 10) doesn't cut it short; old bytes in the buffer are discarded before a command; a short error reply fails cleanly | PY-03 |
| `test_docs.py` | 5 | The documentation matches the module: the Python examples in `docs/` and the README run against the simulated board, documented signatures match, every public function has a complete docstring and is in the API reference, links work | none (documentation) |

`mock_mcr_board.py` is not a test file.  It is the simulated board used by the newer tests: it replies to each
command at the byte level, records every command written, and can simulate an unplugged cable.  Because the
real module code runs against it, a change to the board protocol or to `readFWRevision()` may need a matching
change in `mock_mcr_board.py`.

Not covered by this suite (evidence comes from elsewhere):
- PY-04 to PY-07 (static analysis, dependency scan, SBOM, secret scan): the GitHub release workflow, see
  [Next steps](#next-steps-after-a-test-run).
- PY-08: the `publish-pypi` workflow and its integrity report (see step 7).
- PY-09: `collect_repo_controls.py`, see [Repository controls check](#repository-controls-check-py-09-and-the-github-token).
  The PyPI 2FA screenshot is collected by hand.
- PY-12, PY-15: manual review.
- PY-13: the unit tests above plus a review record of every log and print message.
- PY-16 case (c), a reassigned or renamed port: manual test with a real board.
- PY-14: not applicable (the module loads no calibration or configuration files).
- Multi-threaded use: the module is not thread-safe (see `docs/guides/troubleshooting.md`), so this is not tested.

## Where to find the results

1. **Console:** each test is listed with `ok`, `FAIL` or `ERROR`, followed by a summary and the full traceback
   of every failure.
2. **Report file:** written only by `generate_CRA_evidence.py` (after a release), to its `--out` folder, as
   ```
   CRA-TR-002_TheiaMCR_<version>_UnitTests_<date>.md
   ```
   for example `CRA-TR-002_TheiaMCR_v3.5.2_UnitTests_2026-10-07.md`.
   - `<version>` comes from `MCR_REVISION` in `TheiaMCR/TheiaMCR.py`; `generate_CRA_evidence.py` checks that it
     matches the release.
   - `<date>` is the run date only, so running the suite again on the same day overwrites that day's report.
   - The report lists the platform, test counts, pass rate, every test that ran, and the traceback of every
     failure.
   - The "Bugs Discovered" section is generated automatically by matching keywords in the failure messages.
     Treat it as a starting point; check each failure yourself.

## If a test fails

Work through these in order:

1. **Every test, or every test in one file, fails in `setUp`.**  Usually a setup problem, not a module bug.
   - `ModuleNotFoundError: No module named 'TheiaMCR'` or `serial`: run from the project root with
     `python tests/run_all_tests.py`, and check that pyserial is installed.
   - The MCR version printed at the top of the run is not the one you are working on: you are testing a
     different copy of the module.
   - `MCRControl()` no longer initializes against the simulated board: `readFWRevision()` or the initialization
     code changed.  Check that `FW_REVISION_REPLY` in `mock_mcr_board.py` still matches what the module
     expects from a real board.

2. **`ERROR` (an exception was raised).**  The module crashed on an input or board reply it should have
   handled.  For the CRA, a crash is the most serious type of result: fix the module, not the test.

3. **`FAIL` (an assertion did not hold).**  Decide whether the module's behavior changed on purpose:
   - **Not on purpose:** it is a regression.  Fix the module.
   - **On purpose** (for example a new speed range or a new parameter limit): update the test to the new
     behavior, record the change in `history.txt`, and update the docstring and `docs/` if the public behavior changed.
   - Never change a test only to make it pass.  The test is the evidence that the requirement is met.

4. **Timing or memory tests in `test_robustness.py`.**
   - A call took longer than `MAX_CALL_TIME`: check for a new wait or retry loop that has no time limit.  On a
     very slow or busy computer, run the test again before investigating.
   - Memory grew more than `MAX_MEMORY_GROWTH`: check for a list or cache that is added to on every call and
     never cleared.  If you added a `patch(...)` with `return_value` around a repeated call, the Mock itself
     records every call and grows; use a plain function instead.

5. **A new public function has no tests.**  Add it to `test_input_validation.py` (every argument, invalid and
   min/max values).  If it can move a motor, also add it to `test_no_unintended_motion.py`.

6. **"expected failure" or "unexpected success".**  A test marked `@unittest.expectedFailure` checks behavior that
   is a known open item; it counts as passing while the item is open.  "unexpected success" means the item was
   fixed: remove the decorator from that test.  The run fails until you do, as a reminder.  Fix the open items
   (or remove their tests) before the final test run for a release, because the report does not list
   expected failures.

After a fix, run the whole suite again, not only the failing test.

## Next steps after a test run

Do these for each release.  Steps 1–8 are in this repository and on GitHub/PyPI; steps 9–10 are in the CRA
technical file.

### Before the release
1. **Version numbers:** update `MCR_REVISION` in `TheiaMCR/TheiaMCR.py` and `version` in `pyproject.toml`.
2. **History:** add the changes to `history.txt`, including any change in test results or new tests.
3. **Final test run:** run `python tests/run_all_tests.py`.  All tests should pass.  If a failure is
   accepted for this release, record why in the CRA risk assessment (step 9).
4. **Push the code:** commit the changes and merge them into `main` through a pull request (see `CLAUDE.md`).
   The test report is made after the release (step 8) and is not committed: the repository is public.

### Publishing the GitHub release
5. **Create the release** from the pushed `main` commit, on GitHub or with the GitHub CLI:
   - **GitHub:** *Releases* → *Draft a new release* → *Choose a tag*, type the new tag (e.g. `v3.5.2`, no dot
     after the `v`, matching the earlier tags) and create it on publish, target `main` → title (e.g.
     `v3.5.2`) → paste this version's lines from `history.txt` as the release notes → *Publish release*.
   - **GitHub CLI:**
     ```bash
     gh release create v3.5.2 --target main --title "v3.5.2" --notes "<this version's lines from history.txt>"
     ```
   The test report is attached later, by `generate_CRA_evidence.py` (step 8).
   A saved draft does not start the CRA workflow; it runs only when the release is published.
6. **PyPI upload (automatic, after your approval):** publishing the release starts the `publish-pypi` workflow.
   It checks that the release tag, `version` in `pyproject.toml` and `MCR_REVISION` match, and builds the wheel
   and sdist.  The upload job uses the `pypi` environment, which requires a reviewer, so the run stops and waits:
   - Open the run on the GitHub *Actions* tab (it shows *Waiting*), or follow the link in the approval email.
   - Click *Review deployments*, tick `pypi`, optionally add a comment, and click *Approve and deploy*.
   - The workflow then uploads to PyPI with trusted publishing (no API token, and PyPI records which workflow and
     commit built each file) and runs the integrity check.  *Reject* stops the upload; nothing is sent to PyPI.
   - One-time setup (already done for this repository): *Settings* → *Environments* → `pypi` → tick *Required
     reviewers*, add your own GitHub account, leave *Prevent self-review* off, and click *Save protection rules*.
     Without a reviewer in the list the rule is not saved and the upload runs without waiting.

   Do not upload to PyPI with `twine`.  To try the package on TestPyPI first, build it locally with
   `py -m build` and upload with `twine upload --repository testpypi dist/theiamcr-3.5.2*`.
7. **Check the release workflows** (GitHub *Actions* tab).  Both run automatically when the release is
   published.  When they finish, check on the release page that these files are attached:
   - from `cra-security-report`: `cra-evidence-report.html` and the SBOM JSON file.  If the report status is
     `REVIEW REQUIRED`, review the open code-scanning, Dependabot or secret-scanning alerts it lists before
     signing off.
   - from `publish-pypi`: `CRA-GHS-002_TheiaMCR_<tag>_PyPI-Integrity_<date>.md` (date in Pacific time).  It shows that the files on PyPI match
     their published SHA-256, that pip rejects a copy with one byte changed, and that each file's provenance
     names this repository.  The check can also be run at any time with
     `python .github/scripts/verify_pypi_integrity.py --version 3.5.2 --require-provenance`.

   If a workflow failed or files are missing: `cra-security-report` can be run again from the *Actions* tab
   (*Run workflow*, with the release tag).  For `publish-pypi`, open the failed run and use *Re-run failed jobs*.
   If the version check failed, nothing was uploaded: fix the version numbers, delete the release and its tag,
   and create the release again.

8. **Make the CRA evidence** when the workflows in step 7 have finished (see
   [CRA evidence after a release](#cra-evidence-after-a-release-generate_cra_evidencepy)):
   ```bash
   git fetch --tags
   git checkout v3.5.2
   python tests/generate_CRA_evidence.py --out "<evidence folder>"
   git checkout main
   ```
   It runs the unit tests, writes the test report, collects the repository controls folder, and attaches the test
   report to the release.  Then add the PyPI 2FA screenshot to the evidence folder.

### Updating the CRA documents
9. **Update the risk assessment (CRA-RA-002):**
   - **Section 3, test catalog:** fill in Result, Version & Date Tested, and Evidence Reference.
     - PY-01, PY-02, PY-03, PY-10, PY-11: the unit test report from step 8 (attached to the GitHub release).
     - PY-13: the unit test report from step 8 plus the logging review record.
     - PY-16: the unit test report from step 8 for cases (a) and (b), plus the manual test record for case (c).
     - PY-04, PY-05, PY-07: `cra-evidence-report.html` on the GitHub release (include the Actions run number).
     - PY-06: the SBOM JSON file on the GitHub release and the CRA SBOM document.
     - PY-08: the `CRA-GHS-002_TheiaMCR_<tag>_PyPI-Integrity_<date>.md` report on the GitHub release (include the
       Actions run number).
     - PY-09: the `CRA-GHS-002_TheiaMCR_<release>_RepoControls_<date>` evidence folder from step 8, plus the PyPI
       2FA screenshot.
     - Manual review items (PY-12, PY-15): record who reviewed what, on which
       version, and the result.
   - **Section 4, risk register:** if a test result or a fix changes the likelihood, impact or mitigation of a
     risk, update its row and the residual risk.
   - **Section 5, findings summary:** update the counts and the outstanding items.
10. **Archive the evidence:** copy `cra-evidence-report.html`, the SBOM file and the PyPI integrity report from
   the release into the CRA technical file evidence folder (the test report and the repository controls folder are
   already there if step 8 used it as `--out`), so the evidence references in CRA-RA-002 point to files that
   exist there.

### When tests are added or changed
- Name new test files `test_*.py` so `run_all_tests.py` finds them.
- Add the file to the table in [What the suite covers](#what-the-suite-covers) with its CRA test ID.
- If the new tests change which CRA tests have evidence, update the Section 3 rows in CRA-RA-002 at the next
  release.
