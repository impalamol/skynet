@echo off
cd /d E:\aiDzines\Projects\skynet
echo === %date% %time% === > watch_trial.log
"C:\Users\Asus\AppData\Local\Programs\Python\Python311\python.exe" -u watch_trial.py >> watch_trial.log 2>&1
echo exit %errorlevel% >> watch_trial.log
