@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title 2027 섹터 연결 모니터

echo ============================================
echo   2027 섹터 연결 모니터 - 한 번에 실행
echo ============================================

rem --- 1) 파이썬 찾기 ---
set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY (where python >nul 2>&1 && set "PY=python")
if not defined PY (
  echo [오류] 파이썬이 없습니다. https://www.python.org/downloads/ 에서 설치하세요.
  echo        설치 화면에서 "Add python.exe to PATH" 를 꼭 체크하세요.
  pause
  exit /b 1
)

rem --- 2) 패키지 설치 (처음 한 번, requirements.txt가 바뀌면 다시) ---
if not exist ".installed" goto install
fc /b requirements.txt .installed >nul 2>&1 || goto install
goto key
:install
echo [1/4] 필요한 패키지를 설치합니다...
%PY% -m pip install --upgrade pip -q
%PY% -m pip install -r requirements.txt -q
if errorlevel 1 (
  echo [오류] 패키지 설치 실패. 인터넷 연결을 확인하세요.
  pause
  exit /b 1
)
copy /y requirements.txt .installed >nul

rem --- 3) DART 인증키 (환경변수 > dart_key.txt > 입력받아 저장) ---
:key
if not defined DART_API_KEY if exist dart_key.txt set /p DART_API_KEY=<dart_key.txt
if not defined DART_API_KEY (
  echo.
  echo [2/4] OpenDART 인증키가 필요합니다. https://opendart.fss.or.kr 에서 무료 발급
  echo        엔터만 누르면 DART 갱신 없이 저장된 데이터로 분석합니다.
  set /p DART_API_KEY=인증키 입력: 
)
if defined DART_API_KEY (
  if not exist dart_key.txt (echo %DART_API_KEY%>dart_key.txt)
  set "OPTS=--dart --mcap"
) else (
  set "OPTS=--mcap"
)

rem --- 4) 실행 ---
echo.
echo [3/4] 데이터 갱신 및 분석 중... (DART 수집은 수 분 걸릴 수 있습니다)
%PY% run.py %OPTS%
if errorlevel 1 (
  echo [오류] 실행 중 문제가 생겼습니다. 위 메시지를 확인하세요.
  pause
  exit /b 1
)

rem --- 5) 결과 열기 ---
echo.
echo [4/4] 대시보드를 엽니다.
start "" "%~dp0output\dashboard.html"
if /i not "%1"=="/auto" pause
endlocal
