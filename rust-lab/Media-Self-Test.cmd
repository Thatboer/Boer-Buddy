@echo off
setlocal
echo Read-only native media test. No playback, USB, credentials or changes.
"%~dp0bin\windows-x64\boer-buddy-rust-link.exe" --media-self-test
set "RESULT=%ERRORLEVEL%"
echo Exit code: %RESULT%
pause
exit /b %RESULT%
