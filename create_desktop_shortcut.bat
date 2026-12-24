@echo off
setlocal
set "APP_DIR=%~dp0"
set "VBS_PATH=%APP_DIR%launch_app.vbs"
set "DESKTOP_DIR=%USERPROFILE%\Desktop"
set "SHORTCUT_PATH=%DESKTOP_DIR%\Batch Video Downloader.lnk"

powershell -NoProfile -Command "$s=(New-Object -COM WScript.Shell).CreateShortcut('%SHORTCUT_PATH%'); $s.TargetPath='wscript.exe'; $s.Arguments='\"%VBS_PATH%\"'; $s.WorkingDirectory='%APP_DIR%'; $s.IconLocation='shell32.dll,22'; $s.Save()"

echo Desktop shortcut created: %SHORTCUT_PATH%
echo You can now double-click "Batch Video Downloader" on your Desktop anytime!
pause
