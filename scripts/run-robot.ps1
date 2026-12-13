<#
.SYNOPSIS
  Runs Compose UI tests and Robot suites in ONE Robot Framework run (robot-engine/ComposeRobot).
.DESCRIPTION
  Build the APKs first:  .\gradlew :app:assembleDebug :app:assembleDebugAndroidTest
  Report: results\report.html, results\log.html
.EXAMPLE
  .\scripts\run-robot.ps1                             # everything under robot-tests\
  .\scripts\run-robot.ps1 --include Smoke             # only @Smoke Compose tests
  .\scripts\run-robot.ps1 --test "*mute*"             # by name
  $env:SUITES="robot-tests-manual"; $env:NAME="Manual"; .\scripts\run-robot.ps1   # the Manual sample app
  .\scripts\run-robot.ps1 --exclude device            # skip Pi-only checks (e.g. on an emulator)
#>
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$RobotArgs = @())
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONIOENCODING = "utf-8"
$python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
& $python -m robot --pythonpath robot-engine --parser ComposeRobot.ComposeParser `
    --name $(if ($env:NAME) { $env:NAME } else { "Pi-Dash" }) --outputdir results --tagstatexclude compose @RobotArgs $(if ($env:SUITES) { $env:SUITES } else { "robot-tests" })
exit $LASTEXITCODE
