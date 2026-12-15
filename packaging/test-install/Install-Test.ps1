# SPDX-License-Identifier: AGPL-3.0-or-later
# Installs the TEST copy of Board Meeting Minutes Maker (before it is in the Microsoft Store).
# It trusts this build's test certificate on this PC, then installs or updates the app.
# The Store version will not need this.
#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cer = Get-ChildItem "$here\*.cer" | Select-Object -First 1
$msix = Get-ChildItem "$here\*.msix" | Select-Object -First 1
Write-Host "Trusting the test certificate..."
Import-Certificate -FilePath $cer.FullName -CertStoreLocation Cert:\LocalMachine\TrustedPeople | Out-Null
Write-Host "Installing $($msix.Name)..."
Add-AppxPackage -Path $msix.FullName -ForceUpdateFromAnyVersion
Write-Host ""
Write-Host "Done. Open 'Board Meeting Minutes Maker' from the Start menu."
Read-Host "Press Enter to close"
