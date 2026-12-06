# Desinstalador del Revisor de tareas de Classroom
# Uso: doble clic en desinstalar.bat
$ErrorActionPreference = 'Continue'
$Raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
$Modelo = 'qwen3-vl:8b-instruct'

function Paso($t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "    OK  $t" -ForegroundColor Green }
function Pregunta($t) { return ((Read-Host "$t (s/n)") -match '^[sS]') }
function Borrar($ruta) { if (Test-Path $ruta) { Remove-Item -Recurse -Force $ruta -ErrorAction SilentlyContinue } }

Write-Host 'Revisor de tareas de Classroom - desinstalador' -ForegroundColor White
Write-Host "Carpeta: $Raiz"
if (-not (Pregunta 'Esto quitara el Revisor de Classroom de esta PC. Continuar?')) { exit }

Paso 'Cerrando el panel y el navegador del revisor'
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like "*$Raiz*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" |
    Where-Object { $_.CommandLine -like "*$Raiz\perfil_navegador*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep 2
Ok 'Listo'

Paso 'Acceso directo'
Borrar (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Revisor de Classroom.lnk')
Ok 'Quitado del Escritorio'

Paso 'Entorno de Python, sesion de Classroom y datos de revision'
Borrar (Join-Path $Raiz '.venv')
Borrar (Join-Path $Raiz 'perfil_navegador')
Borrar (Join-Path $Raiz 'revision.json')
Borrar (Join-Path $Raiz 'estado.json')
Get-ChildItem $Raiz -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue | ForEach-Object { Borrar $_.FullName }
Ok 'Borrados (la sesion de Classroom guardada en esta PC ya no existe)'

if (Pregunta "Borrar tambien los resultados (CSV y registros de la carpeta 'resultados')?") {
    Borrar (Join-Path $Raiz 'resultados'); Ok 'Resultados borrados'
}

Paso 'IA local'
$ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (Test-Path $ollama) {
    if (Pregunta "Borrar el modelo de IA $Modelo (libera unos 6 GB)?") {
        & $ollama rm $Modelo 2>$null; Ok 'Modelo borrado'
    }
    if (Pregunta 'Desinstalar Ollama por completo? (solo si no lo usas para otra cosa; borra TODOS sus modelos)') {
        Get-Process -Name 'ollama*' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        $unins = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\unins000.exe'
        if (Test-Path $unins) { $p = Start-Process $unins -ArgumentList '/VERYSILENT', '/NORESTART' -PassThru; $p.WaitForExit() }
        Borrar (Join-Path $env:USERPROFILE '.ollama')
        Ok 'Ollama desinstalado'
    }
} else { Ok 'Ollama no esta instalado' }

Write-Host ''
Write-Host 'Nota: uv (el administrador de Python) se deja instalado porque otros programas pueden usarlo.'
if (Pregunta "Borrar la carpeta completa del programa ($Raiz)?") {
    Start-Process cmd -ArgumentList '/c', "timeout /t 3 /nobreak >nul & rmdir /s /q `"$Raiz`"" -WindowStyle Hidden
    Write-Host 'La carpeta se borrara en unos segundos.' -ForegroundColor Green
} else {
    Write-Host 'Desinstalacion terminada. Puedes borrar la carpeta cuando quieras.' -ForegroundColor Green
}
Read-Host 'Presiona Enter para cerrar'
