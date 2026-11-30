# Envia os arquivos de código do Windows para o EC2
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

ssh porto-lab "mkdir -p ~/porto-lab/lab ~/porto-lab/notebooks"
scp lab\*.py porto-lab:~/porto-lab/lab/
if (Test-Path notebooks\*.ipynb) { scp notebooks\*.ipynb porto-lab:~/porto-lab/notebooks/ }

Write-Host "Sincronizado: $(Get-Date -Format HH:mm:ss)" -ForegroundColor Green
ssh porto-lab "ls -la ~/porto-lab/lab"