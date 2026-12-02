$ErrorActionPreference = "Stop"

Write-Host "=== ForgeHarbor Full Validation Suite (Windows) ==="
pytest tests/ -v
forge-harbor run-all --verify-baseline --mode blueprint
Write-Host "=== Validation Complete ==="
