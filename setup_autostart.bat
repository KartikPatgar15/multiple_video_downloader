@echo off
setlocal
set "APP_DIR=%~dp0"
set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "VBS_PATH=%APP_DIR%start_silent.vbs"
set "SHORTCUT_PATH=%STARTUP_DIR%\BatchVideoDownloader.lnk"

echo Creating Windows Startup shortcut...
powershell -NoProfile -Command "$s=(New-Object -COM WScript.Shell).CreateShortcut('%SHORTCUT_PATH%'); $s.TargetPath='wscript.exe'; $s.Arguments='\"%VBS_PATH%\"'; $s.WorkingDirectory='%APP_DIR%'; $s.Save()"

echo Allowing port 8765 on private Wi-Fi networks (may prompt for admin)...
powershell -NoProfile -Command "Start-Process netsh -ArgumentList 'advfirewall firewall add rule name=\"BatchVideoDownloader\" dir=in action=allow protocol=TCP localport=8765 profile=private' -Verb RunAs -Wait" 2>nul

echo Starting Batch Video Downloader in background...
start "" wscript.exe "%VBS_PATH%"

echo Done! It will now auto-start silently every time you log into Windows.
echo Open http://127.0.0.1:8765 on this PC, or check the Mobile (Wi-Fi) URL in the header.
pause
