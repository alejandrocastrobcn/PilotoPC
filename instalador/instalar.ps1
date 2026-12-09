# =====================================================================
#  PilotoPC - instalador automático (Windows 10/11, PowerShell 5.1+)
#  Instala lo que falte (Python, Ollama, Node.js) con winget, prepara la
#  app, elige el modelo de IA según tu tarjeta gráfica, lo descarga,
#  crea accesos directos y abre PilotoPC.
# =====================================================================
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$Raiz = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Raiz
try { $Host.UI.RawUI.WindowTitle = 'Instalando PilotoPC' } catch {}
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}

$script:Problemas = @()
function Titulo([string]$t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok([string]$t) { Write-Host "    [OK] $t" -ForegroundColor Green }
function Aviso([string]$t) { Write-Host "    [!] $t" -ForegroundColor Yellow }
function Fallo([string]$t) { Write-Host "    [X] $t" -ForegroundColor Red; $script:Problemas += $t }

function Actualizar-Path {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$m;$u"
}

function Primera-Ruta([string]$nombre, [string[]]$rutas) {
    foreach ($r in $rutas) { if ($r -and (Test-Path -LiteralPath $r)) { return $r } }
    $c = Get-Command $nombre -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*WindowsApps*' } | Select-Object -First 1
    if ($c) { return $c.Source }
    return $null
}

function Hay-Winget { return [bool](Get-Command winget -ErrorAction SilentlyContinue) }

function Instalar-Con-Winget([string]$id, [string]$nombre, [switch]$Actualizar) {
    if (-not (Hay-Winget)) {
        Fallo "No encuentro 'winget' para instalar $nombre. Instala 'Instalador de aplicaciones' desde Microsoft Store o instala $nombre a mano."
        return
    }
    if ($Actualizar) {
        Write-Host "    Actualizando $nombre..."
        & winget upgrade -e --id $id --accept-package-agreements --accept-source-agreements --silent
    } else {
        Write-Host "    Descargando e instalando $nombre (si Windows pide permiso, pulsa Sí)..."
        & winget install -e --id $id --accept-package-agreements --accept-source-agreements --silent
    }
    Actualizar-Path
}

function Instalar-Desde-Web([string]$url, [string]$argumentos, [string]$nombre) {
    # Plan B si winget no está: descarga el instalador oficial y lo ejecuta en silencio.
    try {
        $archivo = Join-Path $env:TEMP ([IO.Path]::GetFileName($url))
        Write-Host "    Descargando $nombre desde su web oficial..."
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archivo
        if ($archivo -like '*.msi') {
            Start-Process -FilePath 'msiexec.exe' -ArgumentList "/i `"$archivo`" $argumentos" -Wait -Verb RunAs | Out-Null
        } else {
            Start-Process -FilePath $archivo -ArgumentList $argumentos -Wait | Out-Null
        }
        Remove-Item -LiteralPath $archivo -Force -ErrorAction SilentlyContinue
    } catch {
        Aviso "No se pudo instalar $nombre desde la web: $($_.Exception.Message)"
    }
    Actualizar-Path
}

# ------------------------------------------------------------ Python --
function Version-Python([string]$exe, [string[]]$extra) {
    try {
        $v = & $exe @extra -c "import sys, tkinter, venv; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $v) { return [version]("$v".Trim()) }
    } catch {}
    return $null
}

function Buscar-Python {
    $buenas = @('3.12', '3.13', '3.11', '3.10')
    $lanzadores = @("$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe", "$env:windir\py.exe")
    $py = Primera-Ruta 'py' $lanzadores
    if ($py) {
        foreach ($ver in $buenas) {
            $v = Version-Python $py @("-$ver")
            if ($v) { return , @($py, "-$ver") }
        }
    }
    $rutas = @()
    foreach ($ver in $buenas) {
        $n = $ver.Replace('.', '')
        $rutas += "$env:LOCALAPPDATA\Programs\Python\Python$n\python.exe"
        $rutas += "$env:ProgramFiles\Python$n\python.exe"
    }
    foreach ($c in (Get-Command python -All -ErrorAction SilentlyContinue)) {
        if ($c.Source -notlike '*WindowsApps*') { $rutas = @($c.Source) + $rutas }
    }
    foreach ($r in $rutas) {
        if (Test-Path -LiteralPath $r) {
            $v = Version-Python $r @()
            if ($v -and $v -ge [version]'3.10' -and $v -lt [version]'3.14') { return , @($r) }
        }
    }
    return $null
}

# ------------------------------------------------------------- Ollama --
function Version-Ollama {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:11434/api/version' -TimeoutSec 3
        return [version](($r.Content | ConvertFrom-Json).version -replace '[^0-9.].*$', '')
    } catch { return $null }
}

function Arrancar-Ollama([string]$exe) {
    if (Version-Ollama) { return $true }
    $app = Join-Path (Split-Path -Parent $exe) 'ollama app.exe'
    if (Test-Path -LiteralPath $app) { Start-Process -FilePath $app | Out-Null }
    else { Start-Process -FilePath $exe -ArgumentList 'serve' -WindowStyle Hidden | Out-Null }
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 750
        if (Version-Ollama) { return $true }
    }
    return $false
}

function Detectar-VRAM {
    $max = [int64]0
    $clase = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
    foreach ($k in (Get-ChildItem -Path $clase -ErrorAction SilentlyContinue)) {
        try {
            $p = Get-ItemProperty -LiteralPath $k.PSPath -ErrorAction Stop
            foreach ($nombre in @('HardwareInformation.qwMemorySize', 'HardwareInformation.MemorySize')) {
                $v = $p.$nombre
                if ($null -eq $v) { continue }
                if ($v -is [byte[]]) { $b = New-Object byte[] 8; [Array]::Copy($v, $b, [Math]::Min(8, $v.Length)); $v = [BitConverter]::ToInt64($b, 0) }
                $v = [int64]$v
                if ($v -gt $max) { $max = $v }
            }
        } catch {}
    }
    if ($max -le 0) {
        $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
        if ($smi) {
            try {
                $mb = & $smi.Source --query-gpu=memory.total --format=csv,noheader,nounits | Select-Object -First 1
                $max = [int64]("$mb".Trim()) * 1MB
            } catch {}
        }
    }
    return [math]::Round($max / 1GB, 1)
}

# ===================================================================
Write-Host ''
Write-Host '  ==================================================' -ForegroundColor Cyan
Write-Host '     PilotoPC - instalación automática' -ForegroundColor Cyan
Write-Host '     (tarda un rato la primera vez: no cierres esta ventana)' -ForegroundColor Cyan
Write-Host '  ==================================================' -ForegroundColor Cyan

# Quitar la marca de "descargado de Internet" a los archivos de la app
Get-ChildItem -LiteralPath $Raiz -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue

# 1) Python -----------------------------------------------------------
Titulo 'Python'
$python = Buscar-Python
if (-not $python) {
    Instalar-Con-Winget 'Python.Python.3.12' 'Python 3.12'
    $python = Buscar-Python
}
if (-not $python) {
    Instalar-Desde-Web 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' '/quiet InstallAllUsers=0 PrependPath=1 Include_tcltk=1 Include_launcher=1 InstallLauncherAllUsers=0' 'Python 3.12'
    $python = Buscar-Python
}
if (-not $python) {
    Fallo 'No se pudo instalar Python. Instálalo desde https://www.python.org/downloads/ (marca "Add python.exe to PATH") y vuelve a abrir INSTALAR.bat.'
    Read-Host 'Pulsa Intro para cerrar'
    exit 1
}
$pyExe = $python[0]
$pyArgs = @($python | Select-Object -Skip 1)
Ok ("Python {0} ({1})" -f (Version-Python $pyExe $pyArgs), $pyExe)

# 2) Entorno de la app -------------------------------------------------
Titulo 'Preparando PilotoPC (librerías de Python)'
$venvPy = Join-Path $Raiz '.venv\Scripts\python.exe'
$venvPyw = Join-Path $Raiz '.venv\Scripts\pythonw.exe'
if (Test-Path -LiteralPath $venvPy) {
    & $venvPy -c "import sys" 2>$null
    if ($LASTEXITCODE -ne 0) { Aviso 'El entorno anterior estaba roto: lo rehago.'; Remove-Item -LiteralPath (Join-Path $Raiz '.venv') -Recurse -Force }
}
if (-not (Test-Path -LiteralPath $venvPy)) { & $pyExe @pyArgs -m venv (Join-Path $Raiz '.venv') }
if (-not (Test-Path -LiteralPath $venvPy)) {
    Fallo 'No se pudo crear el entorno de Python.'
    Read-Host 'Pulsa Intro para cerrar'
    exit 1
}
& $venvPy -m pip install --upgrade pip --quiet --disable-pip-version-check
& $venvPy -m pip install -r (Join-Path $Raiz 'requirements.txt') --disable-pip-version-check
if ($LASTEXITCODE -ne 0) {
    Fallo 'Falló la instalación de librerías (¿sin Internet?). Vuelve a abrir INSTALAR.bat.'
    Read-Host 'Pulsa Intro para cerrar'
    exit 1
}
Ok 'Librerías instaladas'

Titulo 'Navegador para el modo Navegador'
& $venvPy -m playwright install chromium
if ($LASTEXITCODE -eq 0) { Ok 'Chromium listo' } else { Fallo 'No se pudo descargar Chromium (el modo Navegador puede usar Chrome o Edge: elígelo en la pestaña Navegador).' }

# 3) Node.js (bot de Minecraft) ----------------------------------------
Titulo 'Node.js (para el bot de Minecraft)'
$rutasNode = @("$env:ProgramFiles\nodejs\node.exe", "$env:LOCALAPPDATA\Programs\nodejs\node.exe")
$node = Primera-Ruta 'node' $rutasNode
$verNode = 0
if ($node) { try { $verNode = [int](("" + (& $node -v)).TrimStart('v').Split('.')[0]) } catch {} }
if (-not $node -or $verNode -lt 22) {
    if ($node) { Aviso "Tienes Node $verNode y el bot necesita la 22 o superior." }
    Instalar-Con-Winget 'OpenJS.NodeJS.LTS' 'Node.js LTS'
    $node = Primera-Ruta 'node' $rutasNode
    if ($node) { try { $verNode = [int](("" + (& $node -v)).TrimStart('v').Split('.')[0]) } catch {} }
    if ($node -and $verNode -lt 22) { Instalar-Con-Winget 'OpenJS.NodeJS.LTS' 'Node.js LTS' -Actualizar; try { $verNode = [int](("" + (& $node -v)).TrimStart('v').Split('.')[0]) } catch {} }
    if (-not $node -or $verNode -lt 22) {
        try {
            $lts = Invoke-RestMethod -UseBasicParsing -Uri 'https://nodejs.org/dist/index.json' | Where-Object { $_.lts } | Select-Object -First 1
            Instalar-Desde-Web "https://nodejs.org/dist/$($lts.version)/node-$($lts.version)-x64.msi" '/qn /norestart' 'Node.js LTS'
        } catch { Aviso "No se pudo consultar la versión de Node.js: $($_.Exception.Message)" }
        $node = Primera-Ruta 'node' $rutasNode
        if ($node) { try { $verNode = [int](("" + (& $node -v)).TrimStart('v').Split('.')[0]) } catch {} }
    }
}
if ($node -and $verNode -ge 22) {
    $npm = Join-Path (Split-Path -Parent $node) 'npm.cmd'
    if (-not (Test-Path -LiteralPath $npm)) { $npm = 'npm' }
    Push-Location -LiteralPath (Join-Path $Raiz 'minecraft_bot')
    & $npm install --no-audit --no-fund --loglevel=error
    $rc = $LASTEXITCODE
    Pop-Location
    if ($rc -eq 0) { Ok "Bot de Minecraft listo (Node $verNode)" } else { Fallo 'npm install falló: el bot de Minecraft se intentará instalar al usarlo.' }
} else {
    Fallo 'No se pudo instalar Node.js 22+ (https://nodejs.org). Todo lo demás funciona; solo falta para el bot de Minecraft.'
}

# 4) Ollama + modelo ---------------------------------------------------
Titulo 'Ollama (el motor de IA local)'
$rutasOllama = @("$env:LOCALAPPDATA\Programs\Ollama\ollama.exe", "$env:ProgramFiles\Ollama\ollama.exe")
$ollama = Primera-Ruta 'ollama' $rutasOllama
if (-not $ollama) {
    Instalar-Con-Winget 'Ollama.Ollama' 'Ollama'
    $ollama = Primera-Ruta 'ollama' $rutasOllama
}
if (-not $ollama) {
    Instalar-Desde-Web 'https://ollama.com/download/OllamaSetup.exe' '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' 'Ollama'
    $ollama = Primera-Ruta 'ollama' $rutasOllama
}
$modelo = $null
if (-not $ollama) {
    Fallo 'No se pudo instalar Ollama. Descárgalo de https://ollama.com/download y luego pulsa "Descargar modelo" en PilotoPC.'
} else {
    if (-not (Arrancar-Ollama $ollama)) {
        Fallo 'Ollama está instalado pero no arranca. Ábrelo desde el menú Inicio; PilotoPC descargará el modelo al abrirse.'
    } else {
        $v = Version-Ollama
        if ($v -and $v -lt [version]'0.13.0') {
            Aviso "Tu Ollama ($v) es antiguo para los modelos Qwen3-VL: actualizándolo..."
            Instalar-Con-Winget 'Ollama.Ollama' 'Ollama' -Actualizar
            $ollama = Primera-Ruta 'ollama' $rutasOllama
            Get-Process -Name 'ollama', 'ollama app' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 2
            [void](Arrancar-Ollama $ollama)
        }
        Ok "Ollama funcionando (versión $(Version-Ollama))"

        $cfgRuta = Join-Path $Raiz 'config.json'
        $cfg = $null
        if (Test-Path -LiteralPath $cfgRuta) { try { $cfg = [IO.File]::ReadAllText($cfgRuta) | ConvertFrom-Json } catch { $cfg = $null } }
        if ($cfg -and $cfg.llm -and $cfg.llm.modelo) {
            $modelo = $cfg.llm.modelo
            Ok "Modelo ya configurado: $modelo"
        } else {
            $vram = Detectar-VRAM
            if ($vram -ge 22) { $modelo = 'qwen3-vl:30b' }
            elseif ($vram -ge 7.5 -or $vram -le 0) { $modelo = 'qwen3-vl:8b' }
            else { $modelo = 'qwen3-vl:4b' }
            if ($vram -gt 0) { Ok "Tarjeta gráfica con $vram GB de memoria -> modelo $modelo" } else { Aviso "No pude medir la memoria de la gráfica: uso $modelo" }
            if (-not $cfg) { $cfg = New-Object PSObject }
            if (-not $cfg.llm) { $cfg | Add-Member -NotePropertyName 'llm' -NotePropertyValue (New-Object PSObject) -Force }
            $cfg.llm | Add-Member -NotePropertyName 'modelo' -NotePropertyValue $modelo -Force
            [IO.File]::WriteAllText($cfgRuta, ($cfg | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding($false)))
        }
        Titulo "Descargando el modelo $modelo (varios GB: depende de tu conexión)"
        & $ollama pull $modelo
        if ($LASTEXITCODE -eq 0) { Ok "Modelo $modelo listo" } else { Fallo "No se pudo descargar $modelo ahora. PilotoPC lo intentará de nuevo al abrirse." }
    }
}

# 5) Accesos directos --------------------------------------------------
Titulo 'Accesos directos'
try {
    $shell = New-Object -ComObject WScript.Shell
    $icono = Join-Path $Raiz 'piloto\web\icono.ico'
    $destinos = @(
        (Join-Path ([Environment]::GetFolderPath('Desktop')) 'PilotoPC.lnk'),
        (Join-Path ([Environment]::GetFolderPath('Programs')) 'PilotoPC.lnk')
    )
    foreach ($d in $destinos) {
        $lnk = $shell.CreateShortcut($d)
        $lnk.TargetPath = $venvPyw
        $lnk.Arguments = '"' + (Join-Path $Raiz 'pilotopc.py') + '"'
        $lnk.WorkingDirectory = $Raiz
        if (Test-Path -LiteralPath $icono) { $lnk.IconLocation = "$icono,0" }
        $lnk.Description = 'PilotoPC - IA local que maneja tu PC'
        $lnk.Save()
    }
    Ok 'Icono "PilotoPC" creado en el Escritorio y en el menú Inicio'
} catch {
    Fallo "No se pudieron crear los accesos directos: $($_.Exception.Message). Usa INICIAR.bat."
}

# 6) Fin -------------------------------------------------------------
Write-Host ''
if ($script:Problemas.Count -eq 0) {
    Write-Host '  ==================================================' -ForegroundColor Green
    Write-Host '     Todo listo. Abriendo PilotoPC...' -ForegroundColor Green
    Write-Host '     La próxima vez ábrelo con el icono del Escritorio.' -ForegroundColor Green
    Write-Host '  ==================================================' -ForegroundColor Green
} else {
    Write-Host '  Instalación terminada con avisos:' -ForegroundColor Yellow
    foreach ($p in $script:Problemas) { Write-Host "   - $p" -ForegroundColor Yellow }
}
Start-Process -FilePath $venvPyw -ArgumentList ('"' + (Join-Path $Raiz 'pilotopc.py') + '"') -WorkingDirectory $Raiz
if ($script:Problemas.Count -eq 0) { Start-Sleep -Seconds 6 } else { Read-Host 'Pulsa Intro para cerrar esta ventana' }
exit 0
