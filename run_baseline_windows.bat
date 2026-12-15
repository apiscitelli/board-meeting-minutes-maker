@echo off
REM SPDX-License-Identifier: AGPL-3.0-or-later
REM Baseline test: makes minutes for every transcript in the baseline_input folder
REM and writes a report. Optional: force the engine, e.g.  run_baseline_windows.bat cpu   (or vulkan)
cd /d "%~dp0"
if not exist .venv (
    echo First run: setting up, this takes a minute...
    py -3 -m venv .venv 2>nul || python -m venv .venv
    .venv\Scripts\python -m pip install --quiet --upgrade pip
    .venv\Scripts\python -m pip install --quiet -r requirements.txt
)
if not exist baseline_input mkdir baseline_input
set ENGINE=%1
if "%ENGINE%"=="" set ENGINE=auto
echo Testing with the built-in AI engine (%ENGINE%) ...
.venv\Scripts\python tools\baseline.py baseline_input --both --engine %ENGINE%
if exist baseline_results start "" baseline_results
pause
