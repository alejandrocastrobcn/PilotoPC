# App PilotoPC para Android

App nativa mínima (Java, sin librerías externas, ~80 KB):

- **Busca el PC** en la WiFi: difusión UDP `PILOTOPC?` al puerto 8766 y, si el router la bloquea, prueba las 254
  direcciones de la red en el puerto 8765 (`/api/hola`). Recuerda el PC y, si cambia de IP, lo encuentra por su nombre.
- **Muestra el panel** que sirve el propio PC (`piloto/web/index.html`) en un WebView. Así casi todas las mejoras
  llegan solas con las actualizaciones del PC, sin reinstalar la app.
- **Enciende el PC** apagado (Wake-on-LAN): el PC le pasa sus tarjetas de red en `/api/movil/cita` (`encender`) y la
  app manda el paquete mágico por la WiFi (`nucleo/Despertador.java`, puertos 9 y 7) y entra en cuanto responde.
- **Deja que el PC maneje el móvil** (vista «Móvil» del PC): `EspejoServicio` captura la pantalla con
  *MediaProjection* (Android pregunta cada vez) y la manda en H.264 (o JPEG) por `/ws/movil/espejo`, con el mismo
  formato de imágenes y acuses que la pantalla remota del PC. `ManosServicio` (servicio de accesibilidad, se activa una
  vez a mano) hace los toques, deslizamientos, rueda, zoom, teclas y botones (atrás, inicio, volumen…) y escribe en el
  campo activo. El protocolo de las órdenes está en `piloto/espejo.py`; el núcleo sin Android, en `nucleo/Espejo.java`.
- **Avisa de versiones nuevas de la app**: el PC anuncia `movil/version.json` en `/api/hola` y sirve `PilotoPC.apk` en
  `/app.apk`.

## Publicar una versión nueva

1. Sube `versionCode` (y `versionName`) en `movil/version.json`.
2. Compila (JDK 17+ y el SDK de Android con `platforms;android-36` y `build-tools;35.0.0`):

   ```bash
   cd movil/android
   ANDROID_HOME=/ruta/al/sdk ./gradlew assembleRelease lintRelease
   cp app/build/outputs/apk/release/app-release.apk ../PilotoPC.apk
   ```
3. Pruebas (Robolectric, contra un PilotoPC real en 127.0.0.1:8765): `ANDROID_HOME=... PYTHON=python3 movil/probar.sh`
4. Sube los cambios a GitHub. Los PCs se actualizan solos y la app avisa en el móvil.

La clave de firma (`android/firma/pilotopc.jks`, contraseña `pilotopc`) está en el repositorio a propósito: es una app
de uso personal y así cualquier sesión puede compilar versiones que se instalan encima de la anterior. No la uses para
otras apps.
