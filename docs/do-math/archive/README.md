# Recover the version of do-math that supported subinstances

The [14 December 2026 snapshot](do-math-2026-12-14.zip) preserves the last version of do-math that supported **subinstances**. In that version, an organizer could assign a separate group of researchers to work on a narrower goal. They used the same library as the main investigation.

Use this snapshot to inspect the old implementation or reconstruct it in a separate checkout. The ZIP contains the software and guides. It omits research data, local settings, cached papers and external dependencies. For new research, use the [current running guide](../running.md).

## If you have an existing run

Keep each research run (an **instance**) with the installation that created it, even if you never used subinstances. The program that manages the run, called the **runner**, saves pending work and review decisions in the instance directory. The current runner expects more information in those files. For example, a review in an older queue can identify a proof by name alone. To apply a change of verdict, the current runner also needs to know which version of the proof the reviewer examined. Editing a schema number or removing settings won’t convert the work already in the queue.

Check your setup records and installation history before issuing commands. Even `status` can contact the service that manages Lean builds. If any sessions ran, look under `commands` in a recent `sessions/<id>/input.json` for the installation path. The code at that path may have changed.

The archived runner wrote schema 2 in both `instance.json` and `runner/state.json`. Several earlier releases used the same number. The current runner uses schema 3 for both files. **Leave the instance, its settings and its history intact.** If you can’t establish which installation matches the run, inspect the files offline only.

## Restore the source in a separate checkout

To reconstruct this version, start with the commit below and apply the files from the ZIP. The ZIP contains the 135 source files under `.claude/skills/do-math/`, including guides and runtime tests, plus the repository `README.md` and `docs/do-math/running.md`. At the time of the snapshot, 106 skill files and both public guides had changes missing from the commit.

1. Prepare a fresh checkout of this repository at `791dce382409d118e883e4a5891e64a416f376a8`. Choose a directory that no installation or running process depends on. Extraction replaces files, including both public guides. Keep the ZIP outside this checkout.

2. Open PowerShell at the root of that checkout. Run the commands one at a time and stop on any error. Before checking the commit, make sure `Get-Location` and `git rev-parse --show-toplevel` both show the root of the fresh checkout. Check that `$LASTEXITCODE` is zero after each Git or Python command. Enter the full path to the saved ZIP when prompted.

   ```powershell
   Get-Location
   git rev-parse --show-toplevel
   git rev-parse HEAD
   $zip = Read-Host 'Path to do-math-2026-12-14.zip'
   (Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash
   ```

   Check the commit against step 1 and the ZIP hash against `0b0fd4787d032fc4d88ab8d69970000e7181bdf7e0956f73dbb84b0365dbfa9e`. Letter case makes no difference. If either value differs, stop and obtain the matching checkout or archive before extracting.

3. Extract directly into the checkout root with Python 3.12 or later. The paths inside the ZIP already start at the repository root.

   ```powershell
   python -B -m zipfile -e "$zip" .
   ```

4. Rebuild the Codex copy under `.agents/skills/do-math/` from the restored source. The generator updates **all** skill copies in this checkout. Run the second command only if the first succeeds.

   ```powershell
   python -B .claude/skills/writing-skills/scripts/build_skill_mirrors.py
   python -B .claude/skills/writing-skills/scripts/build_skill_mirrors.py --check
   ```

   If extraction or generation fails or the check reports a difference, resolve the error and repeat from a fresh checkout. A successful check confirms that the generated files agree with the source and the checkout’s conversion rules.

## Before using the restored files

Restoring the software leaves the instance and its saved commands untouched. Before resuming a run, check which installation its saved commands point to. Keep the original paths available to any processes still using them.

Check whether the instance used a shared Lean broker, a service that schedules compilation for several runs in one queue. Keep that service with its matching installation and use a separate broker folder for newer runs.

Restarting the runner can launch research sessions for pending jobs. Once you’ve confirmed that the snapshot matches the run, read `docs/do-math/running.md` and `.claude/skills/do-math/operator/recovery.md` **in the restored checkout**. Before deciding whether to restart the runner, check the dependencies, surviving processes, dispatch controls, outstanding work and permission for unattended use.

### Interpreting earlier results

When checking a question linked to a subinstance, compare the wording of the question with the assigned goal. The archived runner derived a **question ID** from each subinstance goal’s Lean name. For instance, `Small.bound` gave the ID `goal-Small-bound`. If an unrelated question already had that ID, the runner kept its wording and linked the goal to it. Settling or refuting the goal could then mark the question resolved without answering it.

For a proof, check which argument the reviewer examined. The archived runner could apply a verdict to a replacement proof under the same name. Compare both the written argument and the Lean source at review and publication. The written proof could change while the Lean source stayed identical.
