<# : PilotoPC: mover a otro disco (este archivo es .bat y PowerShell a la vez)
@echo off
cd /d "%SystemRoot%"
set "PILOTOPC_MOVER=%~f0"
set "PILOTOPC_MOVER_ARGS=%*"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText($env:PILOTOPC_MOVER, [Text.Encoding]::UTF8))" & exit /b
: fin de la parte .bat #>
# =====================================================================
#  PilotoPC - mover a otro disco (por ejemplo D:) para liberar el C:
#
#  Mueve, si están en el disco C:
#    - PilotoPC (la app, sus librerías y tus datos: ajustes, tareas,
#      resultados, dispositivos vinculados...)
#    - los modelos de IA de Ollama (lo que más ocupa: varios GB)
#    - el navegador que usa el modo Navegador
#  y borra cachés de descargas que ya no hacen falta.
#  Copia, comprueba que todo llegó y solo entonces borra el original.
#  Arregla los iconos y el arranque con Windows, y vuelve a abrir PilotoPC.
#
#  Uso: doble clic. Otro disco: MOVER_A_OTRO_DISCO.bat E:
#  Funciona también descargado suelto (busca PilotoPC por su icono).
# =====================================================================
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
try { $Host.UI.RawUI.WindowTitle = 'PilotoPC: mover a otro disco' } catch {}

$script:Este = $env:PILOTOPC_MOVER
$script:Problemas = @()

function Titulo([string]$t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Ok([string]$t) { Write-Host "    [OK] $t" -ForegroundColor Green }
function Aviso([string]$t) { Write-Host "    [!] $t" -ForegroundColor Yellow }
function Fallo([string]$t) { Write-Host "    [X] $t" -ForegroundColor Red; $script:Problemas += $t }
function Texto([string]$t) { Write-Host "    $t" }

function Tam([double]$b) {
    if ($b -ge 1GB) { return ('{0:N1} GB' -f ($b / 1GB)) }
    if ($b -ge 1MB) { return ('{0:N0} MB' -f ($b / 1MB)) }
    return ('{0:N0} KB' -f ($b / 1KB))
}

function Terminar([int]$codigo) {
    Write-Host ''
    if (-not $env:PILOTOPC_MOVER_SI) { Read-Host 'Pulsa Intro para cerrar esta ventana' | Out-Null }
    exit $codigo
}

function Preguntar([string]$pregunta) {
    if ($env:PILOTOPC_MOVER_SI) { return $true }
    $r = Read-Host "    $pregunta Escribe S y pulsa Intro (N para no)"
    return ($r -match '^\s*[sSyY]')
}

function Limpiar([string]$ruta) {
    if (-not $ruta) { return $null }
    $r = [Environment]::ExpandEnvironmentVariables($ruta.Trim().Trim('"'))
    if ($r.Length -gt 3) { $r = $r.TrimEnd('\', '/') }
    return $r
}

# --- lo que depende de Windows (las pruebas lo sustituyen) ---------------
function Unidad([string]$ruta) { return ([IO.Path]::GetPathRoot($ruta)).TrimEnd('\').ToUpper() }
function Libre([string]$unidad) {
    try { return [double](New-Object IO.DriveInfo ($unidad.Substring(0, 1))).AvailableFreeSpace } catch { return [double]-1 }
}
function Unidad-Sistema { return (Limpiar $env:SystemDrive).ToUpper() }
function Discos-Fijos {
    $sis = Unidad-Sistema
    return @([IO.DriveInfo]::GetDrives() | Where-Object { $_.DriveType -eq 'Fixed' -and $_.IsReady -and $_.Name.Substring(0, 2).ToUpper() -ne $sis })
}
function Base-Destino([string]$unidad) { return "$unidad\" }
function Ruta-Modelos {
    foreach ($ambito in 'User', 'Machine') {
        $v = Limpiar ([Environment]::GetEnvironmentVariable('OLLAMA_MODELS', $ambito))
        if ($v) { return $v }
    }
    return (Join-Path $env:USERPROFILE '.ollama\models')
}
function Ruta-Navegadores {
    $v = Limpiar ([Environment]::GetEnvironmentVariable('PLAYWRIGHT_BROWSERS_PATH', 'User'))
    if ($v -and $v -ne '0') { return $v }
    return (Join-Path $env:LOCALAPPDATA 'ms-playwright')
}
function Rutas-Cache {
    $l = @((Join-Path $env:LOCALAPPDATA 'pip\cache'), (Join-Path $env:LOCALAPPDATA 'npm-cache\_cacache'))
    if ($env:TEMP) { $l += @(Get-ChildItem -LiteralPath $env:TEMP -Directory -Filter 'pilotopc_*' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }) }
    return $l
}

function Buscar-PilotoPC {
    $cand = @()
    if ($script:Este) { $cand += (Split-Path -Parent $script:Este) }
    try {
        $sh = New-Object -ComObject WScript.Shell
        foreach ($l in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'PilotoPC.lnk'),
                         (Join-Path ([Environment]::GetFolderPath('Programs')) 'PilotoPC.lnk'))) {
            if (Test-Path -LiteralPath $l) {
                $k = $sh.CreateShortcut($l)
                $cand += $k.WorkingDirectory
                if ($k.Arguments -match '"([^"]+)[\\/]pilotopc\.py"') { $cand += $Matches[1] }
            }
        }
    } catch {}
    try {
        $run = (Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'PilotoPC' -ErrorAction Stop).PilotoPC
        if ($run -match '"([^"]+)[\\/]pilotopc\.py"') { $cand += $Matches[1] }
    } catch {}
    foreach ($c in $cand) {
        $c = Limpiar $c
        if ($c -and (Test-Path -LiteralPath (Join-Path $c 'pilotopc.py')) -and (Test-Path -LiteralPath (Join-Path $c 'piloto'))) {
            return (Limpiar (Resolve-Path -LiteralPath $c).ProviderPath)
        }
    }
    return $null
}

function Cerrar-Procesos([string[]]$rutas, [bool]$ollama) {
    $mios = @($PID)
    try {
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$PID"
        for ($i = 0; $i -lt 8 -and $p -and $p.ParentProcessId; $i++) {
            $mios += [int]$p.ParentProcessId
            $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)" -ErrorAction SilentlyContinue
        }
    } catch {}
    $cerrar = @()
    foreach ($p in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
        if ($mios -contains [int]$p.ProcessId -or $p.Name -eq 'explorer.exe') { continue }
        $si = $ollama -and ($p.Name -eq 'ollama.exe' -or $p.Name -eq 'ollama app.exe')
        foreach ($r in $rutas) {
            if (($p.ExecutablePath -and $p.ExecutablePath.StartsWith($r, [StringComparison]::OrdinalIgnoreCase)) -or
                ($p.CommandLine -and $p.CommandLine.IndexOf($r, [StringComparison]::OrdinalIgnoreCase) -ge 0)) { $si = $true }
        }
        if ($si) { $cerrar += $p }
    }
    foreach ($p in $cerrar) {
        Texto "Cerrando $($p.Name)"
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    for ($i = 0; $i -lt 30; $i++) {
        $vivos = @($cerrar | Where-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue })
        if ($vivos.Count -eq 0) { break }
        Start-Sleep -Milliseconds 500
    }
    return $cerrar.Count
}

function Copiar([string]$origen, [string]$destino) {
    New-Item -ItemType Directory -Force -Path $destino | Out-Null
    & robocopy $origen $destino /E /COPY:DAT /DCOPY:T /R:2 /W:2 /XJ /MT:8 /NFL /NDL /NP /NJH /NJS | Out-Null
    return ($LASTEXITCODE -lt 8)
}

function Poner-Variable([string]$nombre, [string]$valor) {
    [Environment]::SetEnvironmentVariable($nombre, $valor, 'User')
    Set-Item -Path "Env:$nombre" -Value $valor
}

function Reemplazar([string]$texto, [string]$viejo, [string]$nuevo) {
    return [regex]::Replace($texto, [regex]::Escape($viejo) + '(?=[\\/"]|$)', $nuevo.Replace('$', '$$'), 'IgnoreCase')
}

function Arreglar-Accesos([string]$viejo, [string]$nuevo) {
    $n = 0
    try {
        $sh = New-Object -ComObject WScript.Shell
        $carpetas = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('CommonDesktopDirectory'),
                      [Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Startup'),
                      (Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'),
                      (Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\StartMenu'))
        foreach ($c in $carpetas) {
            if (-not $c -or -not (Test-Path -LiteralPath $c)) { continue }
            foreach ($f in @(Get-ChildItem -LiteralPath $c -Filter '*.lnk' -File -ErrorAction SilentlyContinue)) {
                try {
                    $k = $sh.CreateShortcut($f.FullName)
                    $cambia = $false
                    foreach ($prop in 'TargetPath', 'Arguments', 'WorkingDirectory', 'IconLocation') {
                        $v = [string]$k.$prop
                        if ($v -and $v.IndexOf($viejo, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
                            $k.$prop = Reemplazar $v $viejo $nuevo
                            $cambia = $true
                        }
                    }
                    if ($cambia) { $k.Save(); $n++ }
                } catch {}
            }
        }
        if ($n -eq 0) {     # no había iconos: crearlos como el instalador
            $icono = Join-Path $nuevo 'piloto\web\icono.ico'
            foreach ($d in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'PilotoPC.lnk'),
                             (Join-Path ([Environment]::GetFolderPath('Programs')) 'PilotoPC.lnk'))) {
                $k = $sh.CreateShortcut($d)
                $k.TargetPath = Join-Path $nuevo '.venv\Scripts\pythonw.exe'
                $k.Arguments = '"' + (Join-Path $nuevo 'pilotopc.py') + '"'
                $k.WorkingDirectory = $nuevo
                if (Test-Path -LiteralPath $icono) { $k.IconLocation = "$icono,0" }
                $k.Description = 'PilotoPC - IA local que maneja tu PC'
                $k.Save()
                $n++
            }
        }
    } catch { Aviso "No pude revisar los iconos: $($_.Exception.Message)" }
    try {
        $clave = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
        $run = (Get-ItemProperty -Path $clave -Name 'PilotoPC' -ErrorAction Stop).PilotoPC
        if ($run -and $run.IndexOf($viejo, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
            Set-ItemProperty -Path $clave -Name 'PilotoPC' -Value (Reemplazar $run $viejo $nuevo)
            $n++
        }
    } catch {}
    return $n
}

function Probar-Python([string]$raiz) {
    $py = Join-Path $raiz '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $py)) { return $false }
    $salida = & $py -c "import sys; print(sys.prefix)" 2>$null
    return ($LASTEXITCODE -eq 0 -and "$salida".Trim().StartsWith($raiz, [StringComparison]::OrdinalIgnoreCase))
}

function Abrir-PilotoPC([string]$raiz) {
    $pyw = Join-Path $raiz '.venv\Scripts\pythonw.exe'
    if (-not (Test-Path -LiteralPath $pyw)) { return $false }
    Start-Process -FilePath $pyw -ArgumentList ('"' + (Join-Path $raiz 'pilotopc.py') + '"') -WorkingDirectory $raiz
    return $true
}

function Reparar-PilotoPC([string]$raiz) {
    Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\cmd.exe') -ArgumentList ('/c ""' + (Join-Path $raiz 'INSTALAR.bat') + '""') -WorkingDirectory $raiz
}

# --- piezas comunes ------------------------------------------------------
function Medir([string]$ruta) {
    if (-not $ruta -or -not (Test-Path -LiteralPath $ruta)) { return [double]0 }
    $s = (Get-ChildItem -LiteralPath $ruta -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    if ($s) { return [double]$s }
    return [double]0
}

function Dentro([string]$ruta, [string]$de) {
    $a = $ruta.TrimEnd('\', '/') + '\'
    $b = $de.TrimEnd('\', '/') + '\'
    return $a.Replace('/', '\').StartsWith($b.Replace('/', '\'), [StringComparison]::OrdinalIgnoreCase)
}

function Comprobar([string]$origen, [string]$destino) {
    # ¿Ha llegado cada archivo del original, con el mismo tamaño?
    $hay = @{}
    $d = Limpiar (Resolve-Path -LiteralPath $destino).ProviderPath
    foreach ($f in @(Get-ChildItem -LiteralPath $d -Recurse -Force -File -ErrorAction SilentlyContinue)) {
        $hay[$f.FullName.Substring($d.Length).TrimStart('\', '/').ToLower()] = $f.Length
    }
    $o = Limpiar (Resolve-Path -LiteralPath $origen).ProviderPath
    $faltan = 0; $bytes = [double]0
    foreach ($f in @(Get-ChildItem -LiteralPath $o -Recurse -Force -File -ErrorAction SilentlyContinue)) {
        $rel = $f.FullName.Substring($o.Length).TrimStart('\', '/').ToLower()
        if (-not $hay.ContainsKey($rel) -or $hay[$rel] -ne $f.Length) { $faltan++; $bytes += $f.Length }
    }
    return @{ Faltan = $faltan; Bytes = $bytes }
}

function Borrar([string]$ruta) {
    for ($i = 0; $i -lt 3; $i++) {
        Remove-Item -LiteralPath $ruta -Recurse -Force -ErrorAction SilentlyContinue
        if (-not (Test-Path -LiteralPath $ruta)) { return $true }
        if ($env:ComSpec) { & $env:ComSpec /c "rd /s /q `"$ruta`"" 2>$null | Out-Null }
        if (-not (Test-Path -LiteralPath $ruta)) { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}

function Carpeta-Para-App([string]$base, [string]$origen) {
    # D:\PilotoPC si está libre (o es un traslado a medias desde aquí); si no, D:\PilotoPC 2, 3...
    for ($i = 1; $i -lt 10; $i++) {
        $nombre = 'PilotoPC'
        if ($i -gt 1) { $nombre = "PilotoPC $i" }
        $c = Join-Path $base $nombre
        if (-not (Test-Path -LiteralPath $c)) { return $c }
        $marca = Join-Path $c '.moviendo_desde.txt'
        if ((Test-Path -LiteralPath $marca) -and ((Get-Content -LiteralPath $marca -Raw -ErrorAction SilentlyContinue) -eq $origen)) { return $c }
        if (@(Get-ChildItem -LiteralPath $c -Force -ErrorAction SilentlyContinue).Count -eq 0) { return $c }
    }
    return $null
}

function Mover($e) {
    Titulo "Moviendo $($e.Nombre) ($(Tam $e.Tamano))"
    Texto "$($e.Origen)  ->  $($e.Destino)"
    if ((Dentro $e.Destino $e.Origen) -or (Dentro $e.Origen $e.Destino)) { Fallo "Origen y destino se pisan: no lo muevo."; return $false }
    $libre = Libre (Unidad $e.Destino)
    if ($libre -ge 0 -and $libre -lt ($e.Tamano + 300MB)) {
        Fallo "No cabe en $(Unidad $e.Destino): necesita $(Tam $e.Tamano) y quedan $(Tam $libre)."
        return $false
    }
    New-Item -ItemType Directory -Force -Path $e.Destino | Out-Null
    $marca = Join-Path $e.Destino '.moviendo_desde.txt'
    if ($e.Id -eq 'app') { Set-Content -LiteralPath $marca -Value $e.Origen -NoNewline -Encoding UTF8 }
    Texto 'Copiando... (los archivos grandes tardan un poco)'
    if (-not (Copiar $e.Origen $e.Destino)) { Aviso 'La copia avisó de errores; compruebo qué llegó.' }
    Texto 'Comprobando que ha llegado todo...'
    $c = Comprobar $e.Origen $e.Destino
    if ($c.Faltan -gt 0) {
        Fallo "No se pudieron copiar $($c.Faltan) archivo(s) ($(Tam $c.Bytes)). No borro el original; vuelve a intentarlo con todo cerrado."
        return $false
    }
    Ok 'Copiado y comprobado'
    if ($e.Id -eq 'app') { Remove-Item -LiteralPath $marca -Force -ErrorAction SilentlyContinue }
    if (Borrar $e.Origen) { Ok "Borrado de $(Unidad $e.Origen)" }
    else {
        $queda = Medir $e.Origen
        if ($queda -gt 0) { Aviso "Quedaron $(Tam $queda) en $($e.Origen) (en uso). Puedes borrarlo después a mano." }
        else { Aviso "Quedó la carpeta vacía $($e.Origen) (en uso). Puedes borrarla después." }
    }
    return $true
}

if ($env:PILOTOPC_MOVER_PRUEBA) { . $env:PILOTOPC_MOVER_PRUEBA }

# =====================================================================
Write-Host ''
Write-Host '  PilotoPC: mover a otro disco para liberar espacio' -ForegroundColor Cyan
Write-Host '  ==================================================' -ForegroundColor Cyan

$sistema = Unidad-Sistema

# 1) ¿A qué disco? ------------------------------------------------------
$fijos = @(Discos-Fijos)
$letra = $null
$arg = Limpiar $env:PILOTOPC_MOVER_ARGS
if ($arg -match '^([A-Za-z]):?\\?$') { $letra = $Matches[1].ToUpper() + ':' }
elseif ($fijos | Where-Object { $_.Name -like 'D*' }) { $letra = 'D:' }
elseif ($fijos.Count -eq 1) { $letra = $fijos[0].Name.Substring(0, 2).ToUpper() }
if (-not $letra) {
    if ($fijos.Count -eq 0) { Fallo "Solo encuentro el disco $sistema en este PC: no hay otro disco al que mover las cosas."; Terminar 1 }
    Titulo 'Discos disponibles'
    foreach ($f in $fijos) { Texto "$($f.Name.Substring(0, 2))  $(Tam $f.AvailableFreeSpace) libres  $($f.VolumeLabel)" }
    $letra = (Read-Host '    ¿A qué disco lo muevo? Escribe la letra (por ejemplo D) y pulsa Intro').Trim().TrimEnd(':', '\').ToUpper() + ':'
}
if ($letra -eq $sistema) { Fallo "$letra es el disco del sistema: elige otro."; Terminar 1 }
if (-not ($fijos | Where-Object { $_.Name.Substring(0, 2).ToUpper() -eq $letra })) {
    Fallo "No encuentro el disco $letra (o no es un disco interno). Discos posibles: $((($fijos | ForEach-Object { $_.Name.Substring(0, 2) }) -join ', '))"
    Terminar 1
}
$base = Base-Destino $letra
$libreSistemaAntes = Libre $sistema

# 2) ¿Qué hay que mover? -----------------------------------------------
$raiz = Buscar-PilotoPC
$elementos = @()
Titulo "Buscando lo que ocupa sitio en el disco $sistema"
if (-not $raiz) {
    Aviso 'No encuentro la carpeta de PilotoPC (ni por su icono). Pon este archivo dentro de la carpeta de PilotoPC y ábrelo desde ahí si también quieres moverla.'
} elseif ((Unidad $raiz) -eq $letra) {
    Ok "PilotoPC ya está en $letra ($raiz)"
} else {
    $destApp = Carpeta-Para-App $base $raiz
    if (-not $destApp) { Fallo "No encuentro una carpeta libre en $base para PilotoPC." }
    else { $elementos += [pscustomobject]@{ Id = 'app'; Nombre = 'PilotoPC (app, librerías y tus datos)'; Origen = $raiz; Destino = $destApp; Variable = $null; Tamano = (Medir $raiz) } }
}
$modelos = Ruta-Modelos
if ((Test-Path -LiteralPath $modelos) -and (Unidad $modelos) -ne $letra -and -not ($raiz -and (Dentro $modelos $raiz))) {
    $elementos += [pscustomobject]@{ Id = 'modelos'; Nombre = 'los modelos de IA (Ollama)'; Origen = $modelos; Destino = (Join-Path (Join-Path $base 'Ollama') 'models'); Variable = 'OLLAMA_MODELS'; Tamano = (Medir $modelos) }
} elseif (Test-Path -LiteralPath $modelos) { Ok "Los modelos de IA ya están en $(Unidad $modelos) ($modelos)" }
$navegadores = Ruta-Navegadores
if ((Test-Path -LiteralPath $navegadores) -and (Unidad $navegadores) -ne $letra -and -not ($raiz -and (Dentro $navegadores $raiz))) {
    $elementos += [pscustomobject]@{ Id = 'navegadores'; Nombre = 'el navegador del modo Navegador'; Origen = $navegadores; Destino = (Join-Path $base 'ms-playwright'); Variable = 'PLAYWRIGHT_BROWSERS_PATH'; Tamano = (Medir $navegadores) }
}
$elementos = @($elementos | Where-Object { $_.Tamano -gt 0 -or $_.Id -eq 'app' })
$caches = @(Rutas-Cache | Where-Object { $_ -and (Test-Path -LiteralPath $_) -and (Unidad $_) -eq $sistema })
$tamCaches = [double]0
foreach ($c in $caches) { $tamCaches += Medir $c }

if ($elementos.Count -eq 0 -and $tamCaches -lt 1MB) {
    Ok "No hay nada de PilotoPC que mover del disco $sistema."
    Texto 'Si el disco sigue lleno, lo ocupan otras cosas: mira en Configuración > Sistema > Almacenamiento.'
    Terminar 0
}

Titulo "Esto es lo que haré (al disco $letra)"
$total = [double]0
foreach ($e in $elementos) {
    Texto ("- Mover {0}: {1}" -f $e.Nombre, (Tam $e.Tamano))
    Texto ("    {0}  ->  {1}" -f $e.Origen, $e.Destino)
    $total += $e.Tamano
}
if ($tamCaches -ge 1MB) { Texto ("- Borrar descargas temporales que ya no hacen falta: {0}" -f (Tam $tamCaches)) }
Texto ''
Texto ("Liberará unos {0} en {1}. Libres ahora: {2} en {1} y {3} en {4}." -f (Tam ($total + $tamCaches)), $sistema, (Tam $libreSistemaAntes), (Tam (Libre $letra)), $letra)
if ($raiz) { Texto 'PilotoPC (y la IA) se cerrarán un momento y se volverán a abrir al terminar.' }
Texto 'No pierdes nada: se copia, se comprueba y solo entonces se borra el original.'
Write-Host ''
if (-not (Preguntar '¿Lo hago?')) { Texto 'No he tocado nada.'; Terminar 0 }

# 3) Cerrar PilotoPC y la IA -------------------------------------------
# PilotoPC también, aunque no se mueva: si no, volvería a encender la IA (o el navegador) desde el sitio viejo a mitad
# del traslado, y hasta podría volver a descargar el modelo en el disco lleno.
$rutas = @($elementos | ForEach-Object { $_.Origen })
if ($raiz) { $rutas += $raiz }
$rutas = @($rutas | Select-Object -Unique)
if ($rutas.Count -gt 0) {
    Titulo 'Cerrando PilotoPC y la IA'
    $n = Cerrar-Procesos $rutas ([bool]($elementos | Where-Object { $_.Id -eq 'modelos' }))
    if ($n -eq 0) { Ok 'No estaban abiertos' } else { Ok "Cerrados ($n)" }
}

# 4) Mover (primero lo que más libera) ---------------------------------
$raizFinal = $raiz
$appMovida = $false
foreach ($e in @($elementos | Sort-Object Tamano -Descending)) {
    if (Mover $e) {
        if ($e.Variable) { Poner-Variable $e.Variable $e.Destino; Ok "Desde ahora se usan desde $($e.Destino)" }
        if ($e.Id -eq 'app') { $raizFinal = $e.Destino; $appMovida = $true }
    }
}

# 5) Cachés --------------------------------------------------------------
if ($caches.Count -gt 0) {
    Titulo 'Borrando descargas temporales'
    foreach ($c in $caches) { Borrar $c | Out-Null }
    Ok 'Hecho'
}

# 6) Iconos, arranque con Windows y volver a abrir ----------------------
if ($appMovida) {
    Titulo 'Arreglando los iconos y el arranque con Windows'
    $n = Arreglar-Accesos $raiz $raizFinal
    Ok "Actualizados ($n)"
}
if ($raizFinal) {
    Titulo 'Abriendo PilotoPC'
    if ($appMovida -and -not (Probar-Python $raizFinal)) {
        Aviso 'Las librerías de PilotoPC no arrancan desde el sitio nuevo.'
        if (Preguntar "¿Las reparo ahora con INSTALAR.bat (no borra nada; tarda unos minutos)?") { Reparar-PilotoPC $raizFinal; Ok 'Reparando en otra ventana' }
        else { Texto "Cuando quieras: abre INSTALAR.bat en $raizFinal" }
    } elseif (Abrir-PilotoPC $raizFinal) { Ok "PilotoPC abierto desde $raizFinal" }
    else { Aviso "No encuentro su Python en $raizFinal. Abre INSTALAR.bat en esa carpeta." }
}

# 7) Resumen -------------------------------------------------------------
$libreSistemaDespues = Libre $sistema
Write-Host ''
if ($script:Problemas.Count -eq 0) {
    Write-Host '  ==================================================' -ForegroundColor Green
    Write-Host ("     Listo. Espacio libre en {0} ahora {1} (antes {2})" -f $sistema, (Tam $libreSistemaDespues), (Tam $libreSistemaAntes)) -ForegroundColor Green
    if ($appMovida) { Write-Host "     PilotoPC está ahora en $raizFinal" -ForegroundColor Green }
    Write-Host '  ==================================================' -ForegroundColor Green
    Terminar 0
}
Write-Host '  Terminado con avisos:' -ForegroundColor Yellow
foreach ($p in $script:Problemas) { Write-Host "   - $p" -ForegroundColor Yellow }
Write-Host ("  Espacio libre en {0} ahora {1} (antes {2})" -f $sistema, (Tam $libreSistemaDespues), (Tam $libreSistemaAntes))
Terminar 1
