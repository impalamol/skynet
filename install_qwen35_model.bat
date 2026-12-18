@echo off
setlocal
 title SKYNET - Install Qwen3.5 4B
 echo.
 echo SKYNET FREE LOCAL MODEL INSTALLER
 echo Model: qwen3.5:4b (Ollama, Apache-2.0)
 echo Approximate download: 3.3-4.0 GB; additional runtime memory is required.
 echo This downloads the model only. It does NOT switch SKYNET's active model.
 echo.
 where ollama >nul 2>nul
 if errorlevel 1 (
   echo Ollama CLI was not found on PATH. Start or install Ollama first.
   pause
   exit /b 1
 )
 echo Before switching, ensure Windows has at least 5.5 GB free RAM and total RAM use is below 88%%.
 echo Your previous SKYNET report showed 93%% RAM usage, so do NOT switch until resource use falls.
 echo.
 choice /M "Download Qwen3.5 4B now"
 if errorlevel 2 exit /b 0
 ollama pull qwen3.5:4b
 if errorlevel 1 (
   echo.
   echo Model download failed. Existing model was not changed.
   pause
   exit /b 1
 )
 echo.
 echo Download complete. The active model is unchanged.
 echo Restart SKYNET, run "model status", then request a model switch only if RAM is available.
 pause
endlocal
