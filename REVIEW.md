# Review guidelines

Use these when reviewing a pull request in this repository. Review as someone who did not write the code.

## What counts as a serious problem

- A change that can corrupt a `.drt` file or produce one DaVinci Resolve refuses or imports wrongly.
- Any path that overwrites the user's source `.drt` or media, or writes outside the chosen output folder.
- Real media, personal paths, channel names or credentials added to the repository.
- Code that runs shell commands built from file names or timeline text without safe quoting.
- A change to `.drt` reading or writing without a test and a fixture.
- A change that edits a test in `tests/acceptance/` only to make it pass.

## How to report

- Give the file and line for every finding, and say what goes wrong and when.
- Skip anything CI already checks: formatting, lint and test failures.
- Report at most five minor points (naming, style, small simplifications). Do not repeat a point that has been addressed.
- If you find nothing serious, say so plainly instead of looking for something to report.
