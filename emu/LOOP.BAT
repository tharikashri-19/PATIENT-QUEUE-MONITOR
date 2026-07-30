@echo off
cls
echo.
echo  PQMS 8086 - DOSBox Bridge Running...
echo  Watching C:\SHARED\CMD.TXT for Flask commands.
echo  Keep this window open!
echo.
:LOOP
IF NOT EXIST C:\SHARED\CMD.TXT GOTO LOOP
PQMS.exe
DEL C:\SHARED\CMD.TXT
GOTO LOOP
