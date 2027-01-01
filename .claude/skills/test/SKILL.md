---
name: test
description: Build Vision and launch it fullscreen so the user can play it. Use when the user types /test or asks to open, run or play the game.
argument-hint: "[Lumen|ReSTIR|SSGI|SSAO] [-Sky] [-Cascades] [-NoRibbonBounce]"
---

# Play test

Open Vision for the player. Arguments, if any: `$ARGUMENTS`

1. Look for running `UnrealEditor` processes. If Vision is already open, say so and ask before closing or relaunching it. The editor must be closed for the build.
2. From the project root, run the launcher in the background. Turn a bare mode name into `-RenderMode <mode>` and pass the other switches through. With no arguments, use the defaults.

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Play-Vision.ps1
   ```

3. If the build fails, show the compiler errors and stop.
4. The launcher exits as soon as the game starts, so its exit code does not show that the game loaded. Poll `Saved\Logs\Vision.log` for up to a minute until it contains `Bringing up level for play` and the process is responding. Check that the log was written after this launch, then look for `Error:` and `Fatal` lines.
5. Report whether the game is up and any errors. Leave it running for the player.
