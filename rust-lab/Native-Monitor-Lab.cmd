@echo off
cd /d "%~dp0"
echo EXPERIMENTAL monitor only. Close the normal BOER Buddy PC Manager first.
echo No firmware is flashed. AI, voice, music and deck integration are disabled.
set /p "answer=Type Y to open the read-only native USB monitor: "
if /i not "%answer%"=="Y" exit /b 1
bin\windows-x64\boer-buddy-rust-link.exe --port auto --native-monitor
pause
