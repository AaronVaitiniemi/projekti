@echo off
setlocal
cd /d C:\TradingBot\TB1-1

if not exist out_live_acc1 mkdir out_live_acc1

echo [%date% %time%] START run_v13.bat >> out_live_acc1\bat_v13.log
where python >> out_live_acc1\bat_v13.log 2>&1
python --version >> out_live_acc1\bat_v13.log 2>&1

python -m live.run_live --config live\config_v13_bplus.yaml >> out_live_acc1\run_v13.log 2>&1

echo [%date% %time%] END run_v13.bat exit=%errorlevel% >> out_live_acc1\bat_v13.log
endlocal
