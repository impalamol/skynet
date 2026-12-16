@echo off
cd /d E:\aiDzines\Projects\skynet
set PY="C:\Users\Asus\AppData\Local\Programs\Python\Python311\python.exe"
echo === %date% %time% === > install_youtube.log
%PY% -m pip install -U youtube-transcript-api yt-dlp >> install_youtube.log 2>&1
echo pip exit %errorlevel% >> install_youtube.log
%PY% -u yt_check.py 5UgPJhyJmlM >> install_youtube.log 2>&1
echo DONE >> install_youtube.log
