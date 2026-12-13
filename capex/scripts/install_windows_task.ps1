# 매주 월요일 07:10에 갱신하는 Windows 예약 작업을 등록합니다. PowerShell에서 실행:
#   powershell -ExecutionPolicy Bypass -File scripts\install_windows_task.ps1
$bat = Join-Path $PSScriptRoot "run_update.bat"
schtasks /Create /F /TN "CapexRadarWeekly" /SC WEEKLY /D MON /ST 07:10 /TR "`"$bat`""
Write-Host "등록 완료: 작업 스케줄러 > CapexRadarWeekly (매주 월 07:10)"
