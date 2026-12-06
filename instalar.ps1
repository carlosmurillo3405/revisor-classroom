# Instalador del Revisor de tareas de Classroom (IA local)
# Uso: doble clic en instalar.bat  (o: powershell -ExecutionPolicy Bypass -File instalar.ps1)
$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Raiz
$Modelo = 'qwen3-vl:8b-instruct'
$Version = (Get-Content (Join-Path $Raiz 'VERSION') -ErrorAction SilentlyContinue | Select-Object -First 1)

function Paso($t)  { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok($t)    { Write-Host "    OK  $t" -ForegroundColor Green }
function Aviso($t) { Write-Host "    !!  $t" -ForegroundColor Yellow }
function Fallo($t) { Write-Host "    XX  $t" -ForegroundColor Red; Read-Host 'Presiona Enter para salir'; exit 1 }

Write-Host "Revisor de tareas de Classroom - instalador v$Version" -ForegroundColor White
Write-Host 'Se instalara: entorno de Python (uv), Ollama y el modelo de IA local (~8 GB en total).'

# ---------------------------------------------------------------- requisitos
Paso 'Revisando requisitos minimos'
if (-not [Environment]::Is64BitOperatingSystem) { Fallo 'Se necesita Windows de 64 bits.' }
$os = [Environment]::OSVersion.Version
if ($os.Major -lt 10) { Fallo 'Se necesita Windows 10 u 11.' }
Ok "Windows $($os.Major) de 64 bits"

$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { Fallo 'No se encontro Microsoft Edge. Instalalo y vuelve a correr el instalador.' }
Ok 'Microsoft Edge'

$ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
if ($ram -lt 16) { Aviso "Tienes $ram GB de RAM; se recomiendan 16 GB o mas (32 GB ideal)." } else { Ok "$ram GB de RAM" }

$libre = [math]::Round((Get-PSDrive -Name $Raiz.Substring(0, 1)).Free / 1GB)
if ($libre -lt 15) { Fallo "Se necesitan al menos 15 GB libres en el disco (tienes $libre GB)." }
Ok "$libre GB libres en disco"

$gpu = $null
try { $gpu = & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1 } catch { }
if ($gpu) {
    $partes = $gpu.Split(',')
    $vram = [int]($partes[1].Trim())
    if ($vram -ge 7500) { Ok "Tarjeta de video: $($partes[0].Trim()) ($([math]::Round($vram / 1024)) GB)" }
    else { Aviso 'Tu tarjeta de video tiene menos de 8 GB: la IA ira lenta.' }
} else {
    Aviso 'No se detecto tarjeta NVIDIA: la IA usara el procesador (lento, unos minutos por alumno).'
}

# ---------------------------------------------------------------- python
Paso 'Python (uv)'
$uv = $null
$cmd = Get-Command uv -ErrorAction SilentlyContinue
if ($cmd) { $uv = $cmd.Source }
if (-not $uv) {
    Write-Host '    Instalando uv (administrador de Python de Astral)...'
    powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
    $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if (-not (Test-Path $uv)) { Fallo 'No se pudo instalar uv.' }
}
Ok 'uv listo'

Paso 'Entorno de Python y librerias'
if (-not (Test-Path (Join-Path $Raiz '.venv\Scripts\python.exe'))) {
    & $uv venv --python 3.12 (Join-Path $Raiz '.venv')
    if ($LASTEXITCODE -ne 0) { Fallo 'No se pudo crear el entorno de Python.' }
}
& $uv pip install --python (Join-Path $Raiz '.venv\Scripts\python.exe') -r (Join-Path $Raiz 'requirements.txt')
if ($LASTEXITCODE -ne 0) { Fallo 'No se pudieron instalar las librerias.' }
Ok 'Librerias instaladas'

# ---------------------------------------------------------------- ollama
Paso 'IA local (Ollama)'
$ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (-not (Test-Path $ollama)) {
    $inst = Join-Path $env:TEMP 'OllamaSetup.exe'
    Write-Host '    Descargando Ollama (unos 2 GB, puede tardar)...'
    $ProgressPreference = 'SilentlyContinue'
    Invoke-WebRequest 'https://ollama.com/download/OllamaSetup.exe' -OutFile $inst
    $firma = Get-AuthenticodeSignature $inst
    if ($firma.Status -ne 'Valid' -or $firma.SignerCertificate.Subject -notmatch 'Ollama') {
        Remove-Item $inst -ErrorAction SilentlyContinue
        Fallo 'La firma digital del instalador de Ollama no es valida; no se instalo.'
    }
    $p = Start-Process $inst -ArgumentList '/VERYSILENT', '/NORESTART', '/SUPPRESSMSGBOXES' -PassThru
    $p.WaitForExit()
    Remove-Item $inst -ErrorAction SilentlyContinue
}
if (-not (Test-Path $ollama)) { Fallo 'Ollama no se instalo.' }
Ok 'Ollama instalado'

$listo = $false
for ($i = 0; $i -lt 20 -and -not $listo; $i++) {
    try { Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 | Out-Null; $listo = $true }
    catch {
        if ($i -eq 0) { Start-Process (Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama app.exe') }
        Start-Sleep 3
    }
}
if (-not $listo) { Fallo 'Ollama no responde. Abre la app Ollama y vuelve a correr el instalador.' }

Paso "Modelo de IA ($Modelo, unos 6 GB)"
& $ollama pull $Modelo
if ($LASTEXITCODE -ne 0) { Fallo 'No se pudo descargar el modelo. Revisa tu internet y vuelve a intentar.' }
Ok 'Modelo listo'

# ---------------------------------------------------------------- acceso directo
Paso 'Acceso directo en el Escritorio'
$escritorio = [Environment]::GetFolderPath('Desktop')
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $escritorio 'Revisor de Classroom.lnk'))
$s.TargetPath = Join-Path $Raiz 'Abrir panel del revisor.bat'
$s.WorkingDirectory = $Raiz
$s.IconLocation = "$env:SystemRoot\System32\imageres.dll,109"
$s.WindowStyle = 7
$s.Save()
Ok "'Revisor de Classroom'"

# ---------------------------------------------------------------- sesion
Paso 'Iniciar sesion en Classroom'
$perfil = Join-Path $Raiz 'perfil_navegador'
if (-not (Test-Path (Join-Path $perfil '.sesion_lista'))) {
    New-Item -ItemType Directory -Force $perfil | Out-Null
    Write-Host '    Se abrira Edge. Inicia sesion con la cuenta con la que das clase (profesor o coprofesor),'
    Write-Host '    revisa que ves tus clases y CIERRA esa ventana.'
    Start-Process $edge -ArgumentList "--user-data-dir=`"$perfil`"", '--no-first-run', 'https://classroom.google.com'
    Read-Host '    Cuando hayas iniciado sesion y cerrado la ventana, presiona Enter'
    Set-Content (Join-Path $perfil '.sesion_lista') (Get-Date -Format s)
}
Ok 'Sesion guardada (solo en esta PC)'

Write-Host ''
Write-Host 'Instalacion terminada.' -ForegroundColor Green
Write-Host 'Abre "Revisor de Classroom" en tu Escritorio y presiona "Revisar tareas".'
Write-Host 'Cierra los juegos mientras revisa: la IA usa la tarjeta de video.'
$r = Read-Host 'Abrir el panel ahora? (s/n)'
if ($r -match '^[sS]') { Start-Process (Join-Path $Raiz 'Abrir panel del revisor.bat') -WorkingDirectory $Raiz }
