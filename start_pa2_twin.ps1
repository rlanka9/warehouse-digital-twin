param(
    [string]$Graph = ""
)

$ErrorActionPreference = "Stop"
Write-Host "PA2 Warehouse Digital Twin - v0.10.0"
Write-Host ""

if ($Graph -ne "") {
    Write-Host "Exporting PA2 OpenUSD stage..."
    python export_pa2_omniverse.py "$Graph"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "1. Start Studio in another PowerShell:"
Write-Host "   python -m uvicorn studio.app:app --host 127.0.0.1 --port 8000"
Write-Host ""
Write-Host "2. In Studio, start the PA2 Live Simulation."
Write-Host ""
Write-Host "3. In NVIDIA Omniverse/Kit, open:"
Write-Host "   $PSScriptRoot\exports\PA2_Warehouse.usda"
Write-Host ""
Write-Host "4. In Omniverse Script Editor run:"
Write-Host "   $PSScriptRoot\omniverse_pa2_runtime.py"
Write-Host ""
Write-Host "The runtime creates the PA2 overview camera + lighting and starts the live picker bridge."
