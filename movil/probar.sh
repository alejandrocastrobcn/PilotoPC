#!/usr/bin/env bash
# Prueba la app de Android (Robolectric) contra un PilotoPC de verdad en 127.0.0.1:8765.
# Uso: ANDROID_HOME=/ruta/al/sdk PYTHON=python3 movil/probar.sh
set -euo pipefail
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
printf 'APK de prueba' > "$TMP/PilotoPC.apk"
printf '{"versionCode": 99, "versionName": "9.9.9"}' > "$TMP/version.json"
"${PYTHON:-python3}" - "$TMP" <<'PY' &
import sys, time, pathlib
sys.path.insert(0, '.')
tmp = pathlib.Path(sys.argv[1])
from piloto import config, remoto
config.ARCHIVO_CONFIG = tmp / "config.json"
remoto.APK, remoto.APK_VERSION = tmp / "PilotoPC.apk", tmp / "version.json"
from piloto.nucleo import Nucleo
n = Nucleo(); n.cfg["remoto"].update(puerto=8765, pin="123456")
r = remoto.ServidorRemoto(n); r.iniciar()
time.sleep(600)
PY
SERVIDOR=$!
trap 'kill $SERVIDOR 2>/dev/null; rm -rf "$TMP"' EXIT
sleep 2
cd movil/android
PILOTOPC_PRUEBA=1 ./gradlew --no-daemon -q testDebugUnitTest "$@"
