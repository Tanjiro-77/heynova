@echo off
cd /d C:\HeyNova\frontend
npm run build
if errorlevel 1 exit /b 1
npm run electron
