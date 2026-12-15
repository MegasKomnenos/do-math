# Recover the version of do-math that supported subinstances

The [14 December 2026 snapshot](do-math-2026-12-14.zip) preserves the last version of do-math that supported **subinstances**. In that version, an organizer could assign a separate group of researchers to a narrower goal. The group shared its library with the main investigation.

Use the snapshot to inspect the old implementation or restore it in a separate checkout. The ZIP contains the software and guides. You’ll need to supply any research data, local settings, cached papers and external dependencies separately. For new research, use the [current running guide](../running.md).

## If you have an existing run

Keep each research run (an **instance**) with the installation that created it, even if the run never used subinstances. The **runner**, the program that manages the run, saves pending work and review decisions in the instance directory.

The current runner needs information that older files may lack. For example, an older review waiting for publication may identify a proof by name alone. To change a verdict, the current runner also needs to know which version of the proof the reviewer examined. Editing a schema number or removing a setting won’t convert the work already in the queue.

Check your setup records and installation history before issuing commands. Even `status` can contact the service that manages Lean builds. If you’ve run any sessions, look under `commands` in a recent `sessions/<id>/input.json` for the installation path. Check whether anyone has updated the code there since that session began.

The archived runner used schema 2 for both `instance.json` and `runner/state.json`. Several earlier releases used the same number, so it can’t identify this version on its own. The current runner uses schema 3 for both files.

**Leave the instance, its settings and its history intact.** If you can’t establish which installation matches the run, inspect the files offline only.

## Restore the source in a separate checkout

To restore this version, you need both the commit below and the ZIP. The ZIP contains all 135 source files under `.claude/skills/do-math/`, including the guides and runtime tests, plus the repository `README.md` and `docs/do-math/running.md`. Even after accounting for differences in line endings, 106 skill files and both public guides contain changes missing from the commit.

1. Prepare a fresh checkout of this repository at `791dce382409d118e883e4a5891e64a416f376a8`. Use a directory that no installation or running process depends on. Extraction replaces files, including both public guides. Keep the ZIP outside this checkout.

2. Open PowerShell at the root of the new checkout. Run the commands below one at a time. Stop on any error. Check that `$LASTEXITCODE` is zero after each Git or Python command.

   Before checking the commit, verify that `Get-Location` and `git rev-parse --show-toplevel` both show the root of the fresh checkout. When prompted, enter the full path to the saved ZIP.

   ```powershell
   Get-Location
   git rev-parse --show-toplevel
   git rev-parse HEAD
   $zip = Read-Host 'Path to do-math-2026-12-14.zip'
   (Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash
   ```

   Compare the commit with the one in step 1. Check that the ZIP hash matches `0b0fd4787d032fc4d88ab8d69970000e7181bdf7e0956f73dbb84b0365dbfa9e`. Letter case makes no difference. If either value differs, stop and obtain the matching checkout or archive before extracting.

3. Use Python 3.12 or later to extract the files directly into the checkout root. The paths in the ZIP already start at the repository root.

   ```powershell
   python -B -m zipfile -e "$zip" .
   ```

4. Rebuild the Codex copy under `.agents/skills/do-math/` from the restored source. The generator updates **all** skill copies in this checkout. Run the second command only if the first succeeds.

   ```powershell
   python -B .claude/skills/writing-skills/scripts/build_skill_mirrors.py
   python -B .claude/skills/writing-skills/scripts/build_skill_mirrors.py --check
   ```

   If extraction or generation fails or the check reports a difference, resolve the error and repeat the procedure in a fresh checkout. A successful check confirms that the generated files agree with the source and the checkout’s conversion rules.

## Before using the restored files

Restoring the software leaves the instance and its saved commands untouched. Before resuming a run, check which installation those commands point to. Keep the original paths available to any processes still using them.

Check whether the instance used a shared Lean broker. This service schedules compilations for several runs in a single queue. Keep the service with its matching installation and use a separate broker folder for newer runs.

Restarting the runner can launch research sessions for pending jobs. Once you’ve confirmed that the snapshot matches the run, read `docs/do-math/running.md` and `.claude/skills/do-math/operator/recovery.md` **in the restored checkout**. Check the dependencies, surviving processes, dispatch controls, outstanding work and permission for unattended use before deciding whether to restart.

### Interpreting earlier results

When checking a question linked to a subinstance, compare its wording with the assigned goal. The archived runner derived a **question ID** from the Lean name of each goal. For example, `Small.bound` gave the ID `goal-Small-bound`. If an unrelated question already had that ID, the runner linked the goal to it and kept the existing wording. Settling or refuting the goal could then mark the question resolved without answering it.

For a proof, identify the argument the reviewer examined. The archived runner could apply that verdict to a replacement proof under the same name. Compare the written argument and the Lean source at the time of review with the versions in place at publication. The written proof could change while the Lean source stayed identical.
