@echo off
rem start.bat WINDOW|CONSOLE MODULE [ARGUMENTS]: opens one of the programs. If Python 3.13 is missing, it offers to install it.
rem The py of Python's own installer answers with a negative number, so "if errorlevel 1" does not see that it has failed
py -3.13 -c "" >nul 2>nul && goto start
echo.
echo   Python 3.13 is missing. It is free and only has to be installed once.
echo.
choice /c YN /m "  Install it now"
if errorlevel 2 exit /b
py install 3.13 2>nul
py -3.13 -c "" >nul 2>nul && goto start
winget install -e --id Python.Python.3.13
py -3.13 -c "" >nul 2>nul && goto start
echo.
echo   Close this window and open the program again.
echo   If it could not be installed, download it from https://www.python.org
echo.
pause
exit /b
:start
cd /d "%~dp0.."
if /i "%~1"=="WINDOW" (
  start "" pyw -3.13 -m %2 %3 %4
) else (
  py -3.13 -m %2 %3 %4
  pause
)
