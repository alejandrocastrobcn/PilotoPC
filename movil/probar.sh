#!/usr/bin/env bash
# Pruebas de la app de Android 2.0 en la JVM (Robolectric) y lint.
#   ANDROID_HOME=/ruta/al/sdk movil/probar.sh
# Con un PilotoPC 2.0 de prueba en marcha, las pruebas de integración (vincular, entrar por la pasarela, túnel,
# huella, subidas, avisos…) se hacen contra él: PILOTOPC_V2=/ruta/a/su/v2.json
#   v2.json = {"local": token local, "puerto": N, "pc": id, "lan": ["http://IP:N/"], "tunel": "https://…", "ntfy": "http://…"}
# Sin PILOTOPC_V2 esas pruebas se saltan y se prueba todo lo demás.
set -euo pipefail
cd "$(dirname "$0")/android"
./gradlew --no-daemon -q :app:testDebugUnitTest :app:lintDebug "$@"
echo "Pruebas y lint: bien"
