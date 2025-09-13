@echo off
REM PyScriptor MCP Server Startup Script
REM This script starts the PyScriptor MCP server for Claude Desktop

echo Starting PyScriptor MCP Server...
echo Project directory: %~dp0

cd /d "%~dp0"

REM Check if uv is available
uv --version >nul 2>&1
if errorlevel 1 (
    echo Error: UV package manager not found!
    echo Please install UV first: https://docs.astral.sh/uv/
    pause
    exit /b 1
)

REM Start the server
echo Running: uv run python main.py
uv run python main.py

if errorlevel 1 (
    echo Error: Server failed to start!
    pause
    exit /b 1
)

echo Server stopped.
pause