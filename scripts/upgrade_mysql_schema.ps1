# Apply full Alembic migrations to the MySQL DB in .env (DB_TYPE=mysql).
# Run on the machine that can reach DB_HOST (not necessarily your dev PC).
# From project root: .\scripts\upgrade_mysql_schema.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

if (-not $env:FLASK_APP) { $env:FLASK_APP = "manage.py" }

Write-Host "Testing database connection..."
python scripts\check_db_connection.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "Fix DB_* in .env or run this script on the app server." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "Creating any missing tables from models..."
python -m flask ensure-tables
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "Running Alembic migrations (flask setup-database --skip-seed)..."
python -m flask setup-database --skip-seed
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "Done. Restart the Flask app and retry creating a job / pushing to SAP."
