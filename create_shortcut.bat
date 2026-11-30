@echo off
chcp 65001 >nul
title Tao Icon Ngoai Man Hinh - Auto Video Editor AI
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$appDir = '%APP_DIR%';" ^
  "$pyw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source;" ^
  "if (-not $pyw) { $pyw = 'wscript.exe'; $arg = '\"' + (Join-Path $appDir 'run_app_silent.vbs') + '\"' } else { $arg = '\"' + (Join-Path $appDir 'main.py') + '\"' };" ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$lnk = Join-Path $desktop 'Auto Video Editor AI.lnk';" ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$sc = $ws.CreateShortcut($lnk);" ^
  "$sc.TargetPath = $pyw;" ^
  "$sc.Arguments = $arg;" ^
  "$sc.WorkingDirectory = $appDir;" ^
  "$ico = Join-Path $appDir 'assets\app_icon.ico';" ^
  "if (Test-Path $ico) { $sc.IconLocation = $ico + ',0' };" ^
  "$sc.Description = 'Auto Video Editor AI';" ^
  "$sc.Save();" ^
  "Write-Host ('[OK] Da tao icon ngoai Desktop: ' + $lnk)"

echo.
pause
