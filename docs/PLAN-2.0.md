# PilotoPC 2.0 — plan de trabajo

Rama de trabajo: `v2`. El PC del usuario sigue `main` (1.4.x estable) y **solo recibe la 2.0 al final**
(decisión del usuario: «todo junto al final»). Al terminar: versión 2.0.0, merge a `main`, push.

## Decisiones del usuario (no re-preguntar)

| Tema | Decisión |
|---|---|
| Acceso desde fuera de casa | **Túnel integrado** (cloudflared escondido dentro de PilotoPC, sin cuentas) |
| Escribir en el PC desde el móvil | **Teclado del móvil** + barra de teclas especiales |
| Diseño | **Gamer con toque minimalista de Apple**: oscuro, limpio, mucho aire, neón solo en detalles |
| Seguridad | **Vincular con QR una vez + huella** (bloqueo del móvil) al abrir la app |
| Extras (todos) | Avisos en el móvil · Órdenes a la IA por voz · Pasar archivos · Portapapeles compartido · Botones rápidos · Sonido del PC en el móvil · Programar tareas · Grabar macros |
| Dispositivos | **Android (APK)** + **navegador de otro PC**. iPhone no. |
| Entrega | Todo junto al final |
| «Una sola app» | Ollama, Node y el túnel van escondidos dentro: un único icono (bandeja) y una única ventana |

## Arquitectura

```
PC (Windows, Python 3.12, .venv)
 ├─ pilotopc.py ─ app.py: instancia única, bandeja (pystray), ventana (pywebview → Edge WebView2;
 │                si falla: msedge --app), autoarranque, cierre = a la bandeja
 ├─ servidor (aiohttp, hilo propio): UI estática + API REST + WebSockets
 │    /                 interfaz (Svelte compilado en piloto/web/)
 │    /api/...          REST (auth: Bearer token de dispositivo, o token local de la ventana del PC)
 │    /ws               eventos: registro en vivo, estado, avisos, portapapeles
 │    /ws/pantalla      vídeo (H.264/VP8 → WebCodecs; JPEG si no hay WebCodecs) + entrada (clics, teclas)
 │    /ws/sonido        audio del PC (Opus → WebCodecs AudioDecoder)
 ├─ nucleo.py (se mantiene): tareas IA, repeticiones, parada, Minecraft
 ├─ motor.py: Ollama escondido (`ollama serve` sin ventana; cierra la app de Ollama y su autoarranque;
 │            FLASH_ATTENTION=1 + KV q8_0; se apaga al salir)
 ├─ tunel.py: cloudflared escondido (quick tunnel → https://xxx.trycloudflare.com), vigilado y relanzado
 ├─ cita.py: «punto de encuentro» en ntfy.sh: publica la URL actual del túnel CIFRADA (AES-GCM) en un
 │           tema secreto; el móvil la lee para encontrar el PC desde cualquier red. También avisos push.
 ├─ dispositivos.py: vinculación QR (código de un solo uso, 5 min), tokens por dispositivo (guardados con
 │           hash), revocar, registro de conexiones, límites de intentos
 ├─ pantalla/: captura (dxcam; mss de reserva) → codificador (PyAV: h264_nvenc/qsv/amf → libx264 → VP8
 │           → JPEG) → envío con control de congestión; cursor aparte; multi-monitor; calidad adaptativa
 ├─ entrada.py: clics/arrastres/rueda/teclas/texto Unicode (SendInput), teclas especiales
 ├─ sonido.py: captura WASAPI loopback (PyAudioWPatch / soundcard) → Opus
 └─ extras: archivos.py, portapapeles.py, energia.py (apagar, volumen, multimedia), programador.py, macros.py

Android (APK 2.0)
 ├─ Lanzador (web en assets, `/_app/`): vincular (QR con zxing o código corto), lista de PC, huella
 │   (BiometricPrompt) al abrir; llaves cifradas con Android Keystore
 ├─ Pasarela 127.0.0.1 (Java): la WebView carga la interfaz del PC por ella → contexto SEGURO (WebCodecs,
 │   portapapeles) incluso por la WiFi (http), mismo origen; el Controlador elige WiFi o túnel sin recargar
 ├─ Puente JS «PilotoApp»: escanear, huella, voz (SpeechRecognizer/TTS), portapapeles, descargas, avisos
 └─ Servicio de avisos (ntfy en streaming, cifrado) con notificación discreta

Navegador de otro PC
 └─ Lanzador fijo en GitHub Pages: muestra un QR; el móvil vinculado lo escanea y le pasa (cifrado, vía
    ntfy) un acceso propio — como WhatsApp Web. Luego entra por el túnel (HTTPS). Pide el PIN del PC
    en cada sesión (puede ser un ordenador compartido).
```

### Por qué así
- **WebCodecs solo existe en contextos seguros** (HTTPS o localhost). Ventana del PC = localhost ✓;
  túnel = HTTPS ✓; app Android = origen https de assets ✓. Un navegador por la WiFi (http) cae a JPEG.
- **Vídeo comprimido** (H.264 por la gráfica si se puede) ≈ 1–3 Mbit/s frente a ~10 Mbit/s de JPEG.
- **El túnel lo ve Cloudflare** (TLS termina en su borde). Aceptado: servicio de confianza. Los secretos
  (token) nunca viajan en la URL; el contenido de la cita en ntfy va cifrado.
- **UAC / pantalla segura** no se puede ver ni controlar sin un servicio de sistema: limitación conocida.

## Protocolos (mantener coherentes)

- Auth REST: `Authorization: Bearer <token>`; WS: primer mensaje `{"t":"auth","token":...}`.
  Ventana del PC: token local aleatorio por arranque (`?local=`), nunca sale del PC.
- QR de vinculación (JSON, base64url): `{"v":2,"pc":id,"nombre":..,"lan":["ip:puerto"],"tun":url|null,
  "cita":{"tema":..,"clave":..},"codigo":..}` — `codigo` de un solo uso, caduca a los 5 min.
- Cita (ntfy): mensaje = base64(AES-GCM(clave, JSON {"url":..,"lan":[..],"ts":..})). Se publica al
  cambiar la URL y cada 6 h (ntfy guarda 12 h).
- `/ws/pantalla` binario: cabecera de 9 bytes `struct ">BII"` = tipo (1 = vídeo clave, 2 = vídeo delta,
  3 = JPEG) + nº de fotograma + ms; luego los datos (H.264 Annex B / VP8 / JPEG).
  JSON servidor→cliente: `hola` (monitores, control, calidad, fps, pc), `video` (códec, tamaño, monitor,
  motor), `cursor` {x, y normalizados, v, forma}, `stats`, `aviso`, `error`.
  JSON cliente→servidor: `ack` {n} (máx. 3 fotogramas en vuelo; 2 con JPEG), `config` {codecs, calidad,
  fps, monitor}, `clave`, `pausa`, `ping` y entrada: `mover`, `rel`, `boton`, `clic`, `rueda`
  (dy > 0 = arriba, como Windows), `tecla` {tecla, mods}, `tecla_abajo`/`tecla_arriba`, `texto`.
  Cierres: 4401 sin sesión, 4403 sin permiso, 4409 cortado desde el PC, 4429 demasiadas sesiones,
  4500 no se puede capturar (PC bloqueado, pantalla apagada…).
- Lanzador (otro ordenador, GitHub Pages `lanzador/`): QR `pilotopc://lanzador#base64url({"v":2,"t":tema,
  "k":clave,"n":nombre del navegador,"s":ntfy})`. El móvil lo escanea y llama a `POST /api/lanzador {qr}`; el PC
  publica en ese tema, cifrado con esa clave, `{"tipo":"acceso","pc","nombre","url":túnel,"codigo","cita"}`.
  El lanzador canjea el código (`POST /api/vincular`, CORS solo para `/api/hola`, `/api/vincular` y
  `/api/sesion` desde su origen) y entra con `https://túnel/#acceso=LLAVE[&sesion=1]&lanzador=URL`.
  Con «Recordar», guarda {pc, cita, llave}: la próxima vez busca el PC por la cita y entra directo.
- Túnel: `cloudflared tunnel --config motor/cloudflared.yml --no-autoupdate --metrics 127.0.0.1:N --url
  http://127.0.0.1:puerto`; dirección por `/quicktunnel`, conexiones por `/ready`, Job Object en Windows.
  Descarga comprobada (huella SHA-256 de GitHub + firma «Cloudflare, Inc.»). Por el túnel la IP real llega en
  `Cf-Connecting-Ip`; `/api/hola` no dice nombre ni puerto.
- Seguridad: 20 fallos (llave o código) en 10 min desde una IP → bloqueada 15 min (nunca este PC).
  Actividad en `datos/seguridad.json` (`GET /api/seguridad`). «Desvincular todos» renueva también la cita
  y la dirección del túnel. Navegadores sin «Recordar» = temporales (caducan a las 12 h sin uso).
- `/ws/sonido`: tras auth el cliente pide `{"formato":"opus"|"pcm"}`; tramas `0x05`+Opus (48 kHz estéreo)
  o `0x06`+PCM s16 (24 kHz mono). 4403 si el sonido está desactivado en Ajustes.
- Extras (F5), todo en `piloto/extras/` colgado de `servidor.extras[...]`:
  - Avisos: historial de 100 (`GET/DELETE /api/avisos`, `POST /api/avisos/probar`), evento `notificacion`
    {aviso, silencioso}. Al móvil van por ntfy, tema de la cita + `_av`, cifrados con la clave de la cita (el tema
    como dato asociado): `{"v":2,"pc","id","ts","tipo":tarea|seguridad|programada|archivo|pc,"titulo","texto",
    "nivel":info|ok|aviso|error,"envio"?}`. Se agrupan los seguidos (≥4 s entre envíos, tope 150/día).
  - Portapapeles: `GET/POST /api/portapapeles`, historial de 15, imágenes PNG ≤12 MB; evento `portapapeles`
    {entrada} solo a móviles conectados (Ajustes › compartir).
  - Botones rápidos y acciones: `/api/botones` (máx. 48), `POST /api/accion`, `/api/volumen`; acciones
    `sistema{id}` (catálogo con `confirmar`), `atajo{tecla,mods}`, `texto{texto,intro}`, `abrir{destino}`,
    `tarea{nombre}`, `macro{id}`. Apagar/reiniciar dejan un margen con «Cancelar» (`apagado`: epoch).
  - Archivos: solo carpetas personales (las unidades enteras solo se encienden desde el PC). Bajar con
    `POST /api/archivos/enlace` → URL con la llave dentro, vale 10 min (Range, gestor de descargas). Subir por
    trozos de 4 MB (`/api/archivos/subida`, reanudable, 409 si se desfasa). «Enviar al móvil» deja un envío
    (7 días) y un aviso `archivo` con `envio`. Miniaturas `GET /api/archivos/miniatura?ruta&lado=64–512`.
  - Macros: `/api/macros` (máx. 200 de 20 000 pasos); grabar en el PC (`POST /api/macros/grabar`, F12
    termina) o desde la pantalla remota (`{"t":"grabar","si"}` en `/ws/pantalla`); eventos `grabacion` y `macro`.
  - Programador: `/api/programas` (máx. 100); cuándo: `una_vez`, `diario`, `semanal` (0 = lunes), `cada`
    (5–10080 min, con horario opcional), `al_iniciar`; si el PC estaba apagado (>15 min tarde) se salta salvo
    `recuperar`; si está ocupado, reintenta 30 min.
- App Android (F6), Java sin Android en `movil/android/.../nucleo/` (probado en la JVM contra un PilotoPC real):
  - Pasarela: proxy en `127.0.0.1:47613` (o el siguiente libre); la WebView carga de ahí la interfaz del PC
    (contexto seguro y mismo origen → WebCodecs, portapapeles, WS sin CORS). Galleta secreta HttpOnly
    `pilotopc_pasarela`; reescribe Host/Origin; `/_app/` = lanzador de la app (assets); sin PC elegido `/` → 302
    `/_app/` y `/api` → 503 `sin_pc`; si no llega al PC → 502 `sin_conexion` y avisa al Controlador.
  - Controlador: fases del lanzador `bloqueado · vincular · manual · vinculando · lista · buscando · error ·
    conectado`. Busca por WiFi (última IP, IPs del QR, UDP `PILOTOPC?` con id del PC), luego la cita (IP nueva o
    túnel) y comprueba la llave (`GET /api/sesion`). Al perder el camino busca otro sin sacar a nadie de la
    interfaz (3 intentos; luego lo explica en el lanzador y reintenta solo). Con Internet y WiFi mira cada minuto
    si ya llega por la WiFi (salvo con la pantalla remota abierta).
  - `GET /api/movil/cita` (solo móviles vinculados): `{pc, lan, tun, cita}` para ponerse al día tras entrar
    (vinculado con el código corto o la cita renovada al «Desvincular todos»).
  - Vincular sin cámara: el lanzador busca PilotoPC en la WiFi (UDP) y canjea el código corto «ABCD-EFGH».
  - Puente `window.PilotoApp` (`nucleo/Acciones`, envuelto por la actividad): las dos páginas comparten origen,
    así que el permiso va por la ruta de la página a la vista (la actividad la sigue; fuera de la pasarela, nada):
    - Lanzador (`/_app/…`): `estado() → JSON`, `version`, `vincular(texto QR)`, `escanear(id)` → `__pilotoQR(id,
      texto|null)`, `buscarEnWifi`, `vincularCodigo(base, codigo)`, `anadir`, `conectar(pc)`, `reintentar`,
      `verLista`, `olvidar(pc)`, `desbloquear` (solo si está bloqueado), `actualizar`.
    - Interfaz del PC (el resto): `config() → {base:"", token, pc, nombre, ruta}`, `llaveRechazada` (401 o
      `remoto_off`), `cambiarPc`, `olvidarEste`, `pantallaCompleta(si, horizontal)`, `mantenerEncendida(si)`,
      `ajustesApp() → JSON`, `cambiarAjusteApp("huella"|"avisos", si)`, `actualizar`, `leerPortapapeles`,
      `copiar`, `descargar(url, nombre)` (solo enlaces de la pasarela; el gestor de descargas va directo al PC),
      `escuchar(id)` → `__pilotoVoz(id, tipo, texto)`, `pararEscucha`, `hablar(texto ≤ 4000)`, `callar`,
      `escanear(id)`, `version`.
    - De la app a la página: `__pilotoApp(estado)` (lanzador), `__pilotoAtras() → bool` (botón atrás: diálogos,
      pantalla completa, subpantallas; si devuelve false la app pasa a segundo plano), `__pilotoAbrir("avisos")`,
      `__pilotoAjustesApp(json)`.
    - Bloqueada (huella pendiente): el lanzador solo puede `desbloquear` (lo demás se ignora) y `config()` da null.
  - Actividad (`MainActivity`): solo carga la pasarela; cualquier petición a otro sitio se bloquea (403) y los
    enlaces externos tocados por la persona se abren en el navegador. Tras 1 min en segundo plano se bloquea y
    pide la huella (API 28+ BiometricPrompt con huella o PIN; antes, el bloqueo de pantalla). Sin bloqueo de
    pantalla en el móvil no se pide nada.
  - Llaves de los PCs cifradas con AndroidKeyStore (AES-GCM), fuera de las copias de seguridad.
  - Enlace `pilotopc://vincular?…` (QR leído con otra cámara): pregunta «¿Vincular con «X»?» antes de nada.
  - Avisos: servicio en primer plano (`specialUse`) escucha la cita ntfy de cada PC y los muestra como
    notificación (seguridad con prioridad alta), salvo los del PC que está a la vista. Arranca con el móvil.
  - «Enviar a mi PC» desde Compartir: solo `content://` de otras apps; subida reanudable en un servicio
    (`dataSync`) con progreso y Cancelar.
  - Actualizar: descarga `/app.apk` del PC, comprueba paquete y versión, instala con PackageInstaller.

## Fases (todas en la rama v2)

- [x] F1 Base: servidor aiohttp + auth + eventos; app (ventana pywebview + bandeja + instancia única);
      motor Ollama escondido; migración de config; dependencias y arranque tolerante a fallos
- [x] F2 Interfaz: sistema de diseño + todas las pantallas (Inicio/IA, modos, registro, resultados,
      tareas, ajustes, modelo, 🩺, dispositivos) — escritorio y móvil
- [x] F3 Pantalla remota: captura, codificadores, WebCodecs, entrada, gestos, teclado, multi-monitor,
      calidad adaptativa, sonido
- [x] F4 Acceso desde cualquier red: cloudflared, cita ntfy, vinculación QR, dispositivos,
      seguridad (límites, registro), lanzador para otro PC (la huella va con la APK, F6)
- [x] F5 Extras: avisos (campana + ntfy cifrado), voz (dictado y lectura), archivos (explorador, subidas
      reanudables, enviar al móvil), portapapeles, botones rápidos, programador, macros (PC y pantalla remota)
- [x] F6 APK 2.0: lanzador, huella, QR, interfaz en assets seguros, puente, avisos, voz, archivos, compartir,
      actualizar (82 pruebas JVM/Robolectric contra un PilotoPC de prueba; lint limpio)
- [x] F7 Pruebas de punta a punta, actualización 1.4.2 → 2.0 simulada, LEEME, 2.0.0, merge a main
      - Actualización real con el código de la 1.4.2 (`pilotopc.py --actualizar`) contra un «GitHub» local con el zip
        de la 2.0: copia, guarda lo viejo en `.copia_seguridad`, el `--finalizar` (ya código 2.0) instala librerías,
        y la 2.0 arranca con la config, tareas, resultados y registros del usuario y avisa «actualizado de 1.4.2».
      - App 1.x del móvil contra un PC 2.0 (su `Descubridor` compilado tal cual): lo encuentra por HTTP y UDP, ve la
        app 20000 y ofrece «Descargar»; en su WebView la 2.0 le enseña «Tu PC ya tiene PilotoPC 2.0» con la descarga.
      - Regresión: F1–F5 (375 comprobaciones) + JVM/Robolectric de Android (82).

## Cómo se prueba (sin el PC del usuario)
- Interfaz: Playwright (Chromium) a tamaño PC y móvil, capturas revisadas.
- Vídeo: el Chromium de Playwright sí decodifica H.264 con WebCodecs → se prueba H.264, VP8 y JPEG.
- ntfy / túnel: imitaciones locales fieles (aquí no hay salida a ntfy.sh ni a Cloudflare): ntfy con poll y SSE,
  cloudflared con métricas y proxy HTTPS que añade Cf-Connecting-Ip. El QR del lanzador se lee con OpenCV.
- Windows (dxcam, WASAPI, SendInput, pywebview, bandeja): código aislado con alternativas; lo que solo
  existe en Windows se prueba en su PC al final y lo cubre 🩺.
