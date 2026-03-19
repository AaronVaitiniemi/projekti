@echo off
setlocal
cd /d C:\TradingBot\TB1-1

if not exist out_live_v13 mkdir out_live_v13

REM If you have a venv, uncomment and fix path if needed:
REM call .venv\Scripts\activate.bat

python -m live.run_live --config live\config_v13.yaml --dry-run >> out_live_v13\run_v13_dry.log 2>&1
endlocal
