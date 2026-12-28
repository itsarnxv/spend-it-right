@echo off
setlocal
cd /d "%~dp0" || exit /b 1

echo Starting Docker Desktop and the Spend It Right demo...
docker desktop start --timeout 120
if errorlevel 1 goto failed

docker compose -f docker-compose.yml -f docker-compose.demo.yml up -d --wait --wait-timeout 120
if errorlevel 1 goto failed

curl.exe --fail --silent --show-error --max-time 8 --retry 5 --retry-all-errors --retry-delay 2 --output NUL http://127.0.0.1:5173/api/v1/health
if errorlevel 1 goto failed

echo Ready. Sign in at http://127.0.0.1:5173/login
if /i not "%~1"=="--check" start "" "http://127.0.0.1:5173/login"
exit /b 0

:failed
echo The demo is not ready. Check Docker Desktop and the error above.
if /i not "%~1"=="--check" pause
exit /b 1
