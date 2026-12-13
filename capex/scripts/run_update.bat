@echo off
chcp 65001 >nul
rem 매주 자동 실행 또는 수동 갱신용. 결과는 reports\latest.html, 기록은 data\update.log
cd /d "%~dp0.."
if not exist data mkdir data
set "VPY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo 먼저 setup_and_run.bat 를 실행하세요.
  pause
  exit /b 1
)
echo [%date% %time%] 갱신 시작 >> data\update.log
"%VPY%" -m capex_radar update --quiet >> data\update.log 2>&1
echo [%date% %time%] 종료 코드 %errorlevel% >> data\update.log
