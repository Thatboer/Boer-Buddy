@echo off
cd /d "%~dp0"
echo Read-only Rust lab self-test. No hardware, credentials or changes.
bin\windows-x64\boer-buddy-rust-link.exe --self-test
set "rc=%errorlevel%"
echo Exit code: %rc%
pause
exit /b %rc%
