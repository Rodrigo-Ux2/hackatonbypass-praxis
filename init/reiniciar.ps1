$ErrorActionPreference = "SilentlyContinue"

$repo = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $repo "backend"
$frontend = Join-Path $repo "frontend"

# Detener procesos del proyecto y cualquier proceso ocupando los puertos 3000/8000.
$ids = @(
  Get-NetTCPConnection -State Listen -LocalPort 3000,8000 -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess
  Get-CimInstance Win32_Process |
    Where-Object {
      $_.CommandLine -like "*$repo*" -and
      ($_.CommandLine -like "*uvicorn*" -or $_.CommandLine -like "*next*")
    } |
    Select-Object -ExpandProperty ProcessId
) | Sort-Object -Unique

$ids | ForEach-Object {
  Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue
}

Start-Sleep -Seconds 2

# Lanzar la API.
Start-Process `
  -FilePath (Join-Path $backend ".venv\Scripts\python.exe") `
  -ArgumentList "-m","uvicorn","core.app:app","--host","127.0.0.1","--port","8000" `
  -WorkingDirectory $backend `
  -WindowStyle Hidden

# Lanzar el frontend.
Start-Process `
  -FilePath "C:\Program Files\nodejs\node.exe" `
  -ArgumentList "node_modules/next/dist/bin/next","dev","--webpack","--hostname","127.0.0.1","--port","3000" `
  -WorkingDirectory $frontend `
  -WindowStyle Hidden

Write-Host "Instancias limpias iniciadas."
Write-Host "Frontend: http://localhost:3000/dashboard"
Write-Host "API:      http://localhost:8000/docs"
Read-Host "Pulsa Enter para cerrar"
