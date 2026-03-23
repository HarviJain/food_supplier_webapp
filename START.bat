@echo off
title Food Supplier Database - Setup and Run
color 0A

echo ============================================
echo   Food Supplier Database - Windows Setup
echo ============================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.8+ from python.org
    pause
    exit /b 1
)

echo [1/4] Installing Python dependencies...
pip install flask flask-cors psycopg2-binary pandas openpyxl --quiet
 pip install psycogy for all products and 
if errorlevel 1 (
    echo [ERROR] Failed to install packages. Check your internet connection.
    pause
    exit /b 1
)
echo       Done.

echo.
echo [2/4] Running ETL - Loading Excel data into PostgreSQL...
python etl_excel_to_postgres.py
if errorlevel 1 (
    echo.
    echo [ERROR] ETL failed. Common causes:
    echo   - Wrong password in etl_excel_to_postgres.py
    echo   - PostgreSQL not running (open pgAdmin and check)
    echo   - Database 'food_supplier_db' does not exist
    echo.
    echo   FIX: Open pgAdmin, create database named 'food_supplier_db',
    echo        then edit the password in etl_excel_to_postgres.py
    pause
    exit /b 1
)
echo       Excel data loaded successfully!

echo.
echo [3/4] Starting Flask backend server...
echo.
echo ============================================
echo   App is running at: http://localhost:5000
echo   Open this URL in your browser!
echo   Press Ctrl+C in this window to stop.
echo ============================================
echo.

python app.py

pause
