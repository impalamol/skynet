@echo off
cd /d E:\aiDzines\Projects\skynet
echo === %date% %time% === > agent_trial.log
"C:\Users\Asus\AppData\Local\Programs\Python\Python311\python.exe" -u agent_trial.py >> agent_trial.log 2>&1
echo exit %errorlevel% >> agent_trial.log
