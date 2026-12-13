@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
title CapEx 레이더 설치 및 실행
cd /d "%~dp0"

echo ============================================================
echo   CapEx 레이더 - 설치, 첫 실행, 주간 자동 실행 등록
echo ============================================================
echo.

rem ---------- 1. 파이썬 찾기 ----------
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
  python --version >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo [1/6] 파이썬이 없습니다.
  where winget >nul 2>&1
  if errorlevel 1 (
    echo   https://www.python.org/downloads/ 에서 설치한 뒤 이 파일을 다시 실행하세요.
    echo   설치 화면에서 "Add python.exe to PATH"를 꼭 체크하세요.
    goto :fail
  )
  set /p ANS="  winget으로 Python 3.12를 설치할까요? (Y/N) "
  if /i not "!ANS!"=="Y" goto :fail
  winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
  if errorlevel 1 goto :fail
  echo   설치가 끝났습니다. 이 창을 닫고 setup_and_run.bat를 한 번 더 실행하세요.
  pause
  exit /b 0
)
for /f "tokens=*" %%v in ('%PY% --version') do echo [1/6] %%v 확인

rem ---------- 2. 가상환경과 패키지 ----------
if not exist ".venv\Scripts\python.exe" (
  echo [2/6] 가상환경을 만듭니다...
  %PY% -m venv .venv
  if errorlevel 1 goto :fail
) else (
  echo [2/6] 가상환경 있음
)
set "VPY=%~dp0.venv\Scripts\python.exe"
"%VPY%" -m pip install --quiet --upgrade pip
"%VPY%" -m pip install --quiet -r requirements.txt
if errorlevel 1 goto :fail
echo       패키지 설치 완료

rem ---------- 3. API 키 (.env) ----------
if exist ".env" (
  findstr /r /c:"^DART_API_KEY=..*" .env >nul 2>&1
  if errorlevel 1 (
    echo [3/6] .env에 DART_API_KEY가 비어 있어 다시 입력받습니다.
    goto :askkeys
  )
  echo [3/6] .env 있음 - 저장된 키를 씁니다
  goto :keysdone
)
:askkeys
echo [3/6] 처음 한 번만 입력합니다.
echo   - SEC(미국 공시)는 키 대신 이름과 이메일을 씁니다. 예: Hong Gildong hong@example.com
set /p SECUA="    이름과 이메일: "
echo   - DART 인증키: https://opendart.fss.or.kr 에서 무료 발급 (로그인 ^> 인증키 신청)
set /p DARTKEY="    DART 인증키: "
echo   - 선택: 한국은행 ECOS 인증키 (한국 10년물, 코스피). 없으면 Enter
set /p ECOSKEY="    ECOS 인증키: "
> .env echo SEC_USER_AGENT="!SECUA!"
>> .env echo DART_API_KEY=!DARTKEY!
>> .env echo ECOS_API_KEY=!ECOSKEY!
echo       .env 저장 완료 (키를 바꾸려면 .env를 메모장으로 고치세요)
:keysdone

rem ---------- 4. 점검 ----------
echo [4/6] 설정과 접속을 점검합니다...
"%VPY%" -m capex_radar doctor
if errorlevel 1 (
  echo       일부 항목이 없거나 접속되지 않습니다. 가능한 데이터로 계속 진행합니다.
)

rem ---------- 5. 첫 실행 ----------
if not exist data mkdir data
echo [5/6] 공시 데이터를 받아 분석합니다. 처음에는 5~10분 걸립니다...
"%VPY%" -m capex_radar update --open
if errorlevel 1 goto :fail

rem ---------- 6. 매주 자동 실행 ----------
echo [6/6] 매주 월요일 07:10 자동 실행을 등록합니다...
schtasks /Create /F /TN "CapexRadarWeekly" /SC WEEKLY /D MON /ST 07:10 /TR "\"%~dp0scripts\run_update.bat\"" >nul
if errorlevel 1 (
  echo       등록하지 못했습니다. 이 파일을 마우스 오른쪽 버튼 ^> 관리자 권한으로 실행해 보세요.
) else (
  echo       등록 완료: 작업 스케줄러 ^> CapexRadarWeekly
)

echo.
echo ============================================================
echo   완료. 보고서: %~dp0reports\latest.html
echo   요약:  %~dp0reports\summary.md   엑셀: reports\companies.csv
echo   다음부터는 매주 월요일에 자동으로 갱신됩니다.
echo   지금 다시 갱신하려면 scripts\run_update.bat 를 더블클릭하세요.
echo   자동 실행을 끄려면: schtasks /Delete /TN CapexRadarWeekly /F
echo ============================================================
pause
exit /b 0

:fail
echo.
echo 중단되었습니다. 위 메시지를 확인하세요.
pause
exit /b 1
