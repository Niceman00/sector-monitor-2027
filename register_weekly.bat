@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 매주 월요일 오전 8시에 run_monitor.bat 를 자동 실행하도록 등록합니다.
echo (먼저 run_monitor.bat 를 한 번 실행해 인증키를 저장해 두세요)
schtasks /create /f /tn "SectorMonitor2027" /sc weekly /d MON /st 08:00 /tr "\"%~dp0run_monitor.bat\" /auto"
if errorlevel 1 (echo [오류] 등록 실패) else (echo 등록 완료. 해제: schtasks /delete /tn SectorMonitor2027 /f)
pause
