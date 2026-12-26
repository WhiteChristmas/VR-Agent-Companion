@echo off
setlocal
cd /d "%~dp0bridge"
set "NAIWA_IP="
for /f "delims=" %%I in ('powershell.exe -NoProfile -Command "(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Sort-Object { $_.NetIPv4Interface.InterfaceMetric } | Select-Object -First 1).IPv4Address.IPAddress | Select-Object -First 1"') do set "NAIWA_IP=%%I"
if not defined NAIWA_IP (
    echo No active network. Connect to the same network as your headset.
    pause
    exit /b 1
)
echo VR Agent Companion - use only on a trusted private network.
echo LAN PC tool requests require the Windows control center instead of this launcher.
echo Headset address: %NAIWA_IP%:8765
echo Keep this window open. Press Ctrl+C to stop.
uv run python -u server.py --host "%NAIWA_IP%" --port 8765
if errorlevel 1 pause
