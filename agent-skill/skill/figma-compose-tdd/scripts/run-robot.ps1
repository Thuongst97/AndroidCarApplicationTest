<#
.SYNOPSIS
  Runs Compose UI tests in ONE Robot Framework run with the ComposeRobot engine shipped with this skill.
.DESCRIPTION
  Run from the project root. Build the APKs first: .\gradlew :app:assembleDebug :app:assembleDebugAndroidTest
  Env: ANDROID_SERIAL (device), NAME (report title), OUTDIR (default results), PYTHON.
  Report: results\report.html, results\log.html
.EXAMPLE
  & .github\skills\figma-compose-tdd\scripts\run-robot.ps1 robot-tests-app
  & .github\skills\figma-compose-tdd\scripts\run-robot.ps1 --include Smoke robot-tests-app
#>
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$RobotArgs = @())
$ErrorActionPreference = "Stop"
if ($RobotArgs.Count -eq 0) { Write-Error "usage: run-robot.ps1 [robot options] <suite folder or .compose file>"; exit 2 }
$skillDir = Split-Path $PSScriptRoot -Parent
$env:PYTHONIOENCODING = "utf-8"
$python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$name = if ($env:NAME) { $env:NAME } else { "Compose UI" }
$out = if ($env:OUTDIR) { $env:OUTDIR } else { "results" }
& $python -m robot --pythonpath (Join-Path $skillDir "engine") --parser ComposeRobot.ComposeParser `
    --name $name --outputdir $out --tagstatexclude compose @RobotArgs
exit $LASTEXITCODE
