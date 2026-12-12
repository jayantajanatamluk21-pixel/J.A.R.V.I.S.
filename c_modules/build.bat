@echo off
cd /d "%~dp0"
gcc -shared -O2 -o jarvis_native.dll jarvis_native.c
if %ERRORLEVEL% NEQ 0 (
    echo Build failed. Ensure MinGW/gcc is installed.
    exit /b 1
)
echo Built jarvis_native.dll successfully.
