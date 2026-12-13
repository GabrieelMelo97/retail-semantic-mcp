<#
.SYNOPSIS
    End-to-end local runner for Windows PowerShell (equivalent to Makefile targets).
.EXAMPLE
    .\scripts\run_all.ps1
#>
$ErrorActionPreference = "Stop"

Write-Host "==> 1. Generating deterministic omnichannel retail dataset..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "data\warehouse" | Out-Null
.\.venv\Scripts\retail-mcp.exe generate-data --seed 42 --days 180

Write-Host "==> 2. Running dbt build (models, SCD2 snapshot, contracts, unit & data tests)..." -ForegroundColor Cyan
Push-Location dbt_project
..\.venv\Scripts\dbt.exe build --profiles-dir .
Pop-Location

Write-Host "==> 3. Running Python linter (ruff)..." -ForegroundColor Cyan
.\.venv\Scripts\ruff.exe check src tests

Write-Host "==> 4. Running pytest (unit, guardrails & MCP eval suite)..." -ForegroundColor Cyan
.\.venv\Scripts\pytest.exe

Write-Host "==> 5. Generating executive summary report..." -ForegroundColor Cyan
.\.venv\Scripts\retail-mcp.exe report --output docs/assets/executive_summary.md

Write-Host "==> All checks passed!" -ForegroundColor Green
