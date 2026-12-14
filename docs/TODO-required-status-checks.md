# TODO: require status checks on the `main` ruleset (before the next commit to main)

Revision: 261214

**Why:** CRA-CT-002 CT-05 says CI checks must pass before merge (CRA Art. 13(3), Annex I Part I(2)(a) secure by default / Art. 13(5) due care). The `main protection` ruleset has "Require status checks to pass" enabled with **no checks listed**, so nothing is enforced yet. Once checks are required, changes to `main` go through a branch and a pull request. Admin bypass is for emergencies only.

## What exists today (checked 2026-12-14)

| Workflow / source | Check name | Runs on PR? | Manual run (`workflow_dispatch`)? | Use as required check? |
|---|---|---|---|---|
| CodeQL default setup (Settings > Code security) | `Analyze (python)` and `Analyze (actions)` | Yes, PRs to `main` | No (not a workflow file) | **Yes** |
| `cra-security-report.yml` | `CRA §2(3) Evidence Report` | No (release + manual only) | Yes | No, release-time evidence only |
| `publish-pypi.yml` | `Build distribution`, `Publish to PyPI`, `Verify published files (PY-08)` | No (release only) | No | No, would publish |

**Gap:** there is no unit-test workflow and no dependency-review workflow. Tests (`tests/run_all_tests.py`, pytest) are not run in CI.

## Steps

1. **Add a test workflow** (new PR), e.g. `.github/workflows/tests.yml` with `on: [pull_request, push (main), workflow_dispatch]`, one job named `unit-tests` that installs `.[dev]` and runs `python tests/run_all_tests.py` (pin actions to commit SHAs like the other workflows, PY-09).
2. **Optional:** add `.github/workflows/dependency-review.yml` using `actions/dependency-review-action` (job `dependency-review`, `on: pull_request`).
3. **Make the names appear:** a check only shows in the dropdown after it has run in the repo. Open a PR so the workflows run, or run the new workflow from Actions > *workflow* > Run workflow (only works once `workflow_dispatch` is in the file). CodeQL names appear after the first PR runs it.
4. **Add the checks:** GitHub > Settings > Rules > Rulesets > `main protection` > *Require status checks to pass* > **Add checks** and pick: `unit-tests`, `Analyze (python)`, `Analyze (actions)` (and `dependency-review` if added). Save.
5. **Optionally tick** "Require branches to be up to date before merging".
6. **Verify and log:** open a test PR, confirm merge is blocked until checks pass; re-run `collect_repo_controls.py` and update the evidence log (CRA-CT-002 CT-05).

Delete this file once done.
