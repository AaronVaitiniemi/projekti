@echo off
cd /d C:\TradingBot\TB1-1
:loop
python -m live.run_live
timeout /t 5
goto loop
