@echo off
rem Gets the newest RLCraft updater and runs it. Keep this file and run it again whenever there is an update.
rem What it runs: https://github.com/justinrissler/rlcraft-updates/blob/main/updater.ps1
setlocal
title RLCraft updater
set "UPDATER_DIR=%LOCALAPPDATA%\RLCraftUpdater"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; try { [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; [void][IO.Directory]::CreateDirectory($env:UPDATER_DIR); (New-Object Net.WebClient).DownloadFile('https://raw.githubusercontent.com/justinrissler/rlcraft-updates/main/updater.ps1', $env:UPDATER_DIR+'\updater.ps1') } catch { Write-Host ('Could not get the updater, so nothing was changed. Check your internet connection. ' + $_.Exception.Message) -ForegroundColor Red; exit 1 }"
if errorlevel 1 goto end
powershell -NoProfile -ExecutionPolicy Bypass -File "%UPDATER_DIR%\updater.ps1" %*
:end
set "RESULT=%ERRORLEVEL%"
echo.
pause
exit /b %RESULT%
