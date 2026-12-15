@echo off
rem SPDX-License-Identifier: AGPL-3.0-or-later
rem Installs the test copy of Board Meeting Minutes Maker. Windows asks for permission (administrator).
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"%~dp0Install-Test.ps1\"'"
