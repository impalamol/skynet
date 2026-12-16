@echo off
cd /d E:\aiDzines\Projects\skynet
"C:\Users\Asus\AppData\Local\Programs\Python\Python311\python.exe" -u yt_formats.py > yt_formats.log 2>&1
echo exit %errorlevel% >> yt_formats.log
