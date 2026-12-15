"""Encender el PC desde el móvil (Wake-on-LAN).

Con el PC apagado, la app del móvil manda un «paquete mágico» por la WiFi de casa y la tarjeta de red lo arranca.
Aquí está lo que hace falta en el PC:

- qué tarjeta lleva la red de casa (MAC, dirección de difusión y si va por cable o WiFi), para pasárselo al móvil;
- cómo está Windows: si la tarjeta puede encender el PC y si el «Inicio rápido» está quitado (con él, «Apagar» deja
  el PC medio dormido y muchas tarjetas ya no lo despiertan);
- prepararlo con un clic (Windows pide permiso de administrador).

La BIOS no se puede tocar ni comprobar desde Windows: eso lo hace la persona una vez (la interfaz le explica cómo).
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ES_WINDOWS = sys.platform.startswith("win")
_SIN_VENTANA = subprocess.CREATE_NO_WINDOW if ES_WINDOWS else 0

# Adaptadores que no son la tarjeta de verdad (máquinas virtuales, VPN…)
_VIRTUAL = re.compile(r"vethernet|virtualbox|vmware|hyper-v|loopback|tailscale|zerotier|wsl|docker|vpn|tap-|tun|"
                      r"wireguard|hamachi|bluetooth|^br-|^veth|^virbr|^lo$", re.I)
_WIFI = re.compile(r"wi-?fi|wlan|wireless|inal[aá]mbric|802\.11|^wl", re.I)
_CABLE = re.compile(r"ethernet|^eth|^en[ops]|^em\d|local area|área local|area local|gbe|lan\b", re.I)

# Ajustes avanzados de la tarjeta que, según el fabricante, hacen que el paquete mágico encienda el PC
# (*WakeOnMagicPacket es el estándar; S5WakeOnLan = Realtek «Shutdown Wake-On-Lan»; EnablePME = Intel)
CLAVES_AVANZADAS = ("*WakeOnMagicPacket", "S5WakeOnLan", "EnablePME", "*ModernStandbyWoLMagicPacket")
_POWER = r"HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power"


def normalizar_mac(mac: str) -> str | None:
    """«aa-bb-cc-dd-ee-ff» / «aa:bb:…» / «aabbcc…» → «AA:BB:CC:DD:EE:FF» (None si no es una MAC útil)."""
    h = re.sub(r"[^0-9a-fA-F]", "", str(mac or ""))
    if len(h) != 12 or h.strip("0") == "" or h.upper() == "F" * 12:
        return None
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)).upper()


def paquete_magico(mac: str) -> bytes:
    """6 × 0xFF y la MAC 16 veces (102 bytes). Lo usan las pruebas; el de verdad lo manda el móvil."""
    m = normalizar_mac(mac)
    if not m:
        raise ValueError(f"MAC no válida: {mac!r}")
    b = bytes.fromhex(m.replace(":", ""))
    return b"\xff" * 6 + b * 16


def _difusion(ip: str, mascara: str | None, dada: str | None) -> str | None:
    if dada and dada != "0.0.0.0":
        return dada
    if not mascara:
        return None
    try:
        return str(ipaddress.IPv4Network(f"{ip}/{mascara}", strict=False).broadcast_address)
    except ValueError:
        return None


def _tipo_por_nombre(nombre: str) -> str:
    if _WIFI.search(nombre):
        return "wifi"
    if not ES_WINDOWS and os.path.isdir(f"/sys/class/net/{nombre}/wireless"):
        return "wifi"
    if _CABLE.search(nombre):
        return "cable"
    return "otro"


def tarjetas() -> list[dict]:
    """Las tarjetas de red con IP de casa: [{nombre, mac, ip, difusion, tipo, principal}], la principal primero.

    `tipo`: cable · wifi · otro (en Windows se afina después con lo que diga Windows)."""
    from .servidor.descubrir import ip_local, ips_locales
    try:
        import psutil
        direcciones = psutil.net_if_addrs()
        estados = psutil.net_if_stats()
        enlace = getattr(psutil, "AF_LINK", -1)
    except Exception:   # sin psutil no se puede saber la MAC
        return []
    privadas = set(ips_locales())
    principal = ip_local()
    lista = []
    for nombre, addrs in direcciones.items():
        if _VIRTUAL.search(nombre):
            continue
        st = estados.get(nombre)
        if st is not None and not st.isup:
            continue
        mac = next((normalizar_mac(a.address) for a in addrs if a.family == enlace and normalizar_mac(a.address)), None)
        for a in addrs:
            if a.family != socket.AF_INET or a.address not in privadas or not mac:
                continue
            lista.append({"nombre": nombre, "mac": mac, "ip": a.address,
                          "difusion": _difusion(a.address, a.netmask, getattr(a, "broadcast", None)),
                          "tipo": _tipo_por_nombre(nombre), "principal": a.address == principal})
    lista.sort(key=lambda t: (not t["principal"], t["tipo"] != "cable"))
    return lista


# --------------------------------------------------------------------------- Windows ----

SCRIPT_ESTADO = r"""
$ErrorActionPreference = 'SilentlyContinue'
$armadas = @(powercfg /devicequery wake_armed | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$p = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'
$h = Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Power'
$w = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
$t = @(Get-NetAdapter -Physical | ForEach-Object {
  $a = $_
  $pm = Get-NetAdapterPowerManagement -Name $a.Name
  $av = @{}
  foreach ($k in @(CLAVES)) {
    $x = Get-NetAdapterAdvancedProperty -Name $a.Name -RegistryKeyword $k
    if ($x) { $av[$k] = (@($x.RegistryValue) -join ',') }
  }
  [pscustomobject]@{
    nombre = $a.Name; descripcion = $a.InterfaceDescription; mac = $a.MacAddress
    medio = [string]$a.PhysicalMediaType; estado = [string]$a.Status
    magico = [string]$pm.WakeOnMagicPacket; patron = [string]$pm.WakeOnPattern
    apagar = [string]$pm.AllowComputerToTurnOffDevice; avanzado = $av
    armada = ($armadas -contains $a.InterfaceDescription)
  }
})
[pscustomobject]@{ inicio_rapido = $p.HiberbootEnabled; hibernacion = $h.HibernateEnabled; entra_solo = [string]$w.AutoAdminLogon
  tarjetas = $t } |
  ConvertTo-Json -Depth 4 -Compress
"""

# Se ejecuta como administrador. Solo toca las tarjetas que lleva la red de casa (por su MAC).
SCRIPT_PREPARAR = r"""
param([string]$Salida, [string]$Macs)
$ErrorActionPreference = 'Stop'
$hecho = New-Object System.Collections.ArrayList
$fallos = New-Object System.Collections.ArrayList
$macs = @($Macs -split ',' | Where-Object { $_ })
try {
  $k = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'
  $v = (Get-ItemProperty $k -ErrorAction SilentlyContinue).HiberbootEnabled
  if ($v -ne 0) { Set-ItemProperty -Path $k -Name HiberbootEnabled -Value 0 -Type DWord; [void]$hecho.Add('inicio_rapido') }
} catch { [void]$fallos.Add('inicio_rapido: ' + $_.Exception.Message) }
foreach ($a in @(Get-NetAdapter -Physical)) {
  $mac = ($a.MacAddress -replace '-', ':').ToUpper()
  if ($macs -notcontains $mac) { continue }
  $reiniciar = $false
  try {
    $pm = Get-NetAdapterPowerManagement -Name $a.Name
    if ($pm.AllowComputerToTurnOffDevice -eq 'Disabled') {
      Set-NetAdapterPowerManagement -Name $a.Name -AllowComputerToTurnOffDevice Enabled -NoRestart; $reiniciar = $true
    }
    if ($pm.WakeOnMagicPacket -eq 'Disabled') {
      Set-NetAdapterPowerManagement -Name $a.Name -WakeOnMagicPacket Enabled -NoRestart; $reiniciar = $true
      [void]$hecho.Add('magico:' + $a.Name)
    }
    if ($pm.WakeOnPattern -eq 'Enabled') {
      Set-NetAdapterPowerManagement -Name $a.Name -WakeOnPattern Disabled -NoRestart; $reiniciar = $true
    }
  } catch { [void]$fallos.Add($a.Name + ': ' + $_.Exception.Message) }
  foreach ($kw in @(CLAVES)) {
    try {
      $x = Get-NetAdapterAdvancedProperty -Name $a.Name -RegistryKeyword $kw -ErrorAction SilentlyContinue
      if ($x -and (@($x.RegistryValue) -join ',') -ne '1' -and (@($x.ValidRegistryValues) -contains '1')) {
        Set-NetAdapterAdvancedProperty -Name $a.Name -RegistryKeyword $kw -RegistryValue '1' -NoRestart
        $reiniciar = $true; [void]$hecho.Add($kw + ':' + $a.Name)
      }
    } catch { [void]$fallos.Add($a.Name + ' ' + $kw + ': ' + $_.Exception.Message) }
  }
  $armadas = @(powercfg /devicequery wake_armed | ForEach-Object { $_.Trim() })
  if ($armadas -notcontains $a.InterfaceDescription) {
    powercfg /deviceenablewake "$($a.InterfaceDescription)" | Out-Null
    [void]$hecho.Add('despertar:' + $a.Name)
  }
  if ($reiniciar) { try { Restart-NetAdapter -Name $a.Name -Confirm:$false } catch { } }
}
$r = [pscustomobject]@{ ok = ($fallos.Count -eq 0); hecho = @($hecho); fallos = @($fallos) }
[System.IO.File]::WriteAllText($Salida, ($r | ConvertTo-Json -Compress -Depth 3), (New-Object System.Text.UTF8Encoding($false)))
"""


def _claves_ps() -> str:
    return ",".join("'" + k + "'" for k in CLAVES_AVANZADAS)


def _powershell(script: str, timeout: float = 25) -> str | None:
    if not ES_WINDOWS:
        return None
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                           capture_output=True, text=True, timeout=timeout, creationflags=_SIN_VENTANA,
                           encoding="utf-8", errors="replace")
        return r.stdout
    except (OSError, subprocess.SubprocessError):
        return None


def _lista(x) -> list:
    return x if isinstance(x, list) else [] if x is None else [x]


def leer_windows() -> dict | None:
    """Lo que dice Windows de sus tarjetas y del Inicio rápido (None fuera de Windows o si falla)."""
    salida = _powershell(SCRIPT_ESTADO.replace("@(CLAVES)", "@(" + _claves_ps() + ")"))
    if not salida or not salida.strip():
        return None
    try:
        d = json.loads(salida.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None
    d["tarjetas"] = [t for t in _lista(d.get("tarjetas")) if isinstance(t, dict)]
    for t in d["tarjetas"]:
        t["mac"] = normalizar_mac(t.get("mac"))
        if not isinstance(t.get("avanzado"), dict):
            t["avanzado"] = {}
    return d


def _tipo_windows(t: dict) -> str:
    medio = str(t.get("medio") or "")
    if "802.11" in medio or "Wireless" in medio:
        return "wifi"
    if "802.3" in medio:
        return "cable"
    return _tipo_por_nombre(f"{t.get('nombre', '')} {t.get('descripcion', '')}")


def evaluar(lista: list[dict], win: dict | None, windows: bool | None = None, se_abre: bool | None = None) -> dict:
    """Junta las tarjetas y lo que dice Windows en algo que la interfaz pueda enseñar.

    Devuelve {tarjeta, tarjetas, comprobaciones: [{id, ok (True/False/None), titulo, texto}], listo, falta_preparar}."""
    windows = ES_WINDOWS if windows is None else windows
    por_mac = {t["mac"]: t for t in (win or {}).get("tarjetas", []) if t.get("mac")}
    for t in lista:
        w = por_mac.get(t["mac"])
        if w:
            t["tipo"] = _tipo_windows(w)
            t["descripcion"] = w.get("descripcion") or ""
            t["windows"] = w
    principal = lista[0] if lista else None
    comprobaciones = []

    if not principal:
        comprobaciones.append({"id": "tarjeta", "ok": False, "titulo": "Tarjeta de red",
                               "texto": "No encuentro la tarjeta de red de casa. Conecta el PC al router (mejor con cable)."})
    elif principal["tipo"] == "cable":
        comprobaciones.append({"id": "cable", "ok": True, "titulo": "Conectado por cable",
                               "texto": principal.get("descripcion") or principal["nombre"]})
    elif principal["tipo"] == "wifi":
        comprobaciones.append({"id": "cable", "ok": False, "titulo": "Vas por WiFi",
                               "texto": "Con el PC apagado casi ninguna WiFi lo enciende (a lo mejor sí desde suspensión). "
                                        "Para que funcione siempre, conecta un cable de red del PC al router."})
    else:
        comprobaciones.append({"id": "cable", "ok": None, "titulo": "Tarjeta de red",
                               "texto": f"{principal['nombre']}: no sé si es cable o WiFi. Con cable funciona mejor."})

    falta = False
    if principal and windows:
        w = principal.get("windows")
        if not win or not w:
            comprobaciones.append({"id": "windows", "ok": None, "titulo": "Ajustes de la tarjeta",
                                   "texto": "No pude leer los ajustes de energía de la tarjeta de red."})
        else:
            magico = w.get("magico")
            # solo los ajustes avanzados conocidos de 0/1 (los demás, «Preparar» los pone si puede, sin exigirlos)
            avanzado_mal = [k for k in ("*WakeOnMagicPacket", "S5WakeOnLan") if w["avanzado"].get(k) not in (None, "1")]
            if not magico:
                falta = True
                comprobaciones.append({"id": "windows", "ok": None, "titulo": "La tarjeta puede encender el PC",
                                       "texto": "No pude leer sus ajustes de energía: pulsa «Preparar Windows» por si acaso."})
            elif magico == "Unsupported":
                comprobaciones.append({"id": "windows", "ok": False, "titulo": "La tarjeta no admite encender por red",
                                       "texto": "Windows dice que esta tarjeta no sabe despertar el PC con el paquete mágico."})
            else:
                ok = magico == "Enabled" and bool(w.get("armada")) and not avanzado_mal
                falta |= not ok
                comprobaciones.append({"id": "windows", "ok": ok, "titulo": "La tarjeta puede encender el PC",
                                       "texto": "Activado en Windows." if ok else
                                       "Falta activarlo en Windows: pulsa «Preparar Windows»."})
        rapido = (win or {}).get("inicio_rapido")
        hib = (win or {}).get("hibernacion")
        quitado = rapido == 0 or hib == 0
        if win is not None:
            falta |= not quitado
            comprobaciones.append({"id": "inicio_rapido", "ok": quitado, "titulo": "Inicio rápido de Windows quitado",
                                   "texto": "Así «Apagar» apaga de verdad y la tarjeta queda esperando." if quitado else
                                   "Con el Inicio rápido, «Apagar» deja el PC medio dormido y muchas tarjetas no lo "
                                   "despiertan. «Preparar Windows» lo quita (el PC tardará un poco más en arrancar)."})
    elif principal and not windows:
        comprobaciones.append({"id": "windows", "ok": None, "titulo": "Ajustes de la tarjeta",
                               "texto": "Solo sé prepararlo en Windows."})

    comprobaciones.append({"id": "bios", "ok": None, "titulo": "Actívalo en la BIOS (una vez)",
                           "texto": "Windows no puede comprobarlo. Busca «Wake on LAN» o «Power On by PCI-E» y "
                                    "desactiva «ErP»."})
    # Encender sirve de poco si luego PilotoPC no se abre: se abre al entrar en Windows (no antes)
    if se_abre is False:
        comprobaciones.append({"id": "arranque", "ok": False, "titulo": "PilotoPC no se abre al encender el PC",
                               "texto": "Actívalo en Ajustes › General › «Abrir al encender el PC»; si no, el móvil "
                                        "encenderá el PC pero no podrá entrar."})
    elif windows and str((win or {}).get("entra_solo") or "") == "1":
        comprobaciones.append({"id": "arranque", "ok": True, "titulo": "Windows entra solo al arrancar",
                               "texto": "PilotoPC se abrirá solo y el móvil entrará en cuanto esté listo."})
    elif windows:
        comprobaciones.append({"id": "arranque", "ok": None, "titulo": "¿Windows te pide contraseña al arrancar?",
                               "texto": "PilotoPC se abre al entrar en tu cuenta. Si Windows pide contraseña o PIN, el PC "
                                        "se encenderá pero el móvil no podrá entrar hasta que alguien la ponga."})
    publico = [{k: t.get(k) for k in ("nombre", "descripcion", "mac", "ip", "difusion", "tipo", "principal")} for t in lista]
    listo = bool(principal) and all(c["ok"] is not False for c in comprobaciones if c["id"] != "bios")
    return {"windows": windows, "tarjeta": publico[0] if publico else None, "tarjetas": publico,
            "comprobaciones": comprobaciones, "listo": listo, "falta_preparar": falta}


def para_movil(lista: list[dict] | None = None) -> list[dict]:
    """Lo que necesita el móvil para mandar el paquete mágico: [{mac, difusion, ip, tipo}] (cable primero)."""
    lista = tarjetas() if lista is None else lista
    vistos, res = set(), []
    for t in lista:
        if t["mac"] in vistos:
            continue
        vistos.add(t["mac"])
        res.append({"mac": t["mac"], "difusion": t.get("difusion") or "255.255.255.255", "ip": t["ip"], "tipo": t["tipo"]})
    return res[:4]


class Encendido:
    """Estado (con caché: PowerShell tarda un par de segundos) y preparar Windows."""

    def __init__(self, carpeta_temporal=None, se_abre=None):
        self._carpeta = carpeta_temporal
        self._se_abre = se_abre          # () -> bool: «Abrir al encender el PC» activado
        self._cache: tuple[float, dict] | None = None
        self._lock = threading.Lock()
        self.preparando = False

    def estado(self, fresco: bool = False) -> dict:
        with self._lock:
            if not fresco and self._cache and time.time() - self._cache[0] < 15:
                return self._cache[1]
        lista = tarjetas()
        try:
            se_abre = bool(self._se_abre()) if self._se_abre else None
        except Exception:
            se_abre = None
        e = evaluar(lista, leer_windows() if ES_WINDOWS else None, se_abre=se_abre)
        e["preparando"] = self.preparando
        with self._lock:
            self._cache = (time.time(), e)
        return e

    def preparar(self) -> dict:
        """Abre el permiso de administrador de Windows y prepara la tarjeta y el Inicio rápido.

        {ok, cancelado?, hecho, fallos, estado}"""
        if not ES_WINDOWS:
            return {"ok": False, "error": "Solo se puede preparar en Windows."}
        macs = [t["mac"] for t in tarjetas()]
        if not macs:
            return {"ok": False, "error": "No encuentro la tarjeta de red de casa."}
        self.preparando = True
        carpeta = Path(self._carpeta() if callable(self._carpeta) else (self._carpeta or tempfile.gettempdir()))
        carpeta.mkdir(parents=True, exist_ok=True)
        script = carpeta / "pilotopc_encender.ps1"
        salida = carpeta / "pilotopc_encender.json"
        try:
            salida.unlink(missing_ok=True)
            script.write_text(SCRIPT_PREPARAR.replace("@(CLAVES)", "@(" + _claves_ps() + ")"), encoding="utf-8-sig")
            argumentos = ("-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"{}\" -Salida \"{}\" -Macs \"{}\""
                          .format(script, salida, ",".join(macs)))
            lanzar = ("try { Start-Process -FilePath powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
                      + "'" + argumentos.replace("'", "''") + "'; exit 0 } catch { exit 5 }")
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", lanzar], capture_output=True,
                               text=True, timeout=300, creationflags=_SIN_VENTANA)
            if r.returncode == 5 or not salida.exists():
                return {"ok": False, "cancelado": True, "error": "No se dio permiso de administrador: no he cambiado nada.",
                        "estado": self._refrescar()}
            datos = json.loads(salida.read_text(encoding="utf-8-sig"))
            return {"ok": bool(datos.get("ok")), "hecho": _lista(datos.get("hecho")), "fallos": _lista(datos.get("fallos")),
                    "estado": self._refrescar()}
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            return {"ok": False, "error": f"No pude preparar Windows: {e}", "estado": self._refrescar()}
        finally:
            self.preparando = False
            for f in (script, salida):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass

    def _refrescar(self) -> dict:
        self.preparando = False
        time.sleep(1.5)       # la tarjeta se reinicia tras cambiar sus ajustes
        return self.estado(fresco=True)
