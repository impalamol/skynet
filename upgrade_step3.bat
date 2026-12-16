@echo off
rem Skynet upgrade, step 3: qwen3:4b again, with its no-think switch (older Ollama). Output: upgrade_step3.log
cd /d "%~dp0"
set PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe
echo === %date% %time% === > upgrade_step3.log
ollama --version >> upgrade_step3.log 2>&1
"%PY%" -u -X utf8 benchmark.py qwen3:4b >> upgrade_step3.log 2>&1
echo benchmark exit code %errorlevel% >> upgrade_step3.log
echo done > upgrade_step3.done
