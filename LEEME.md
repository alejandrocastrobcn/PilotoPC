# PilotoPC: una IA local que maneja tu PC

PilotoPC es un agente de IA que **sigue tus instrucciones y maneja el ordenador por ti**:
entra en páginas web, rellena cosas, repite tareas las veces que quieras e incluso juega a
**Minecraft** contigo. Usa un **modelo de IA que corre en tu propio PC** (con tu tarjeta
gráfica) a través de Ollama, así que **no gasta créditos ni necesita Internet para pensar**.

**Todo en una sola app**: la IA (Ollama) y el acceso desde fuera de casa van escondidos dentro de PilotoPC. Un solo
icono junto al reloj y una sola ventana.

Tiene tres modos y un control remoto:

| Modo | Qué hace | Cómo "ve" |
|---|---|---|
| 🌐 **Navegador** | Abre webs, hace clic, escribe, rellena formularios, copia datos | Lee la página como una lista de botones y campos (rápido y fiable) |
| 🖥️ **Escritorio** | Usa cualquier programa con ratón y teclado | Mira capturas de pantalla (necesita un modelo con visión) |
| ⛏️ **Minecraft** | Un **bot entra en tu mundo** y obedece: recoge madera, craftea, te sigue, ataca, te da cosas… También puedes darle órdenes **escribiendo en el chat del juego** | Recibe el estado del juego (inventario, bloques, criaturas cerca) |
| 📱 **Móvil y otro PC** | Desde la app de Android (o el navegador de otro ordenador), **desde cualquier red**: órdenes (también por voz), ver y manejar la pantalla, archivos, portapapeles, avisos… Y al revés: **manejar el móvil desde el PC** | App con huella, o el navegador |

### Novedades de la 2.2.0

- **Maneja el móvil desde el PC**: en la nueva sección **Móvil** del PC ves la pantalla del teléfono en directo y lo
  usas con el ratón y el teclado: clic para tocar, arrastrar para deslizar, rueda para desplazar, Ctrl + rueda para
  hacer zoom, y lo que escribes en el PC aparece en el móvil (con tildes, ñ y Ctrl+V). Botones de Atrás, Inicio,
  Apps recientes, volumen, bloquear, captura… Funciona por la WiFi y desde fuera de casa. Necesita la app del móvil
  **2.2.0**, que tu PC te ofrecerá al abrirla. Ver [Manejar el móvil desde el PC](#manejar-el-móvil-desde-el-pc).

### Novedades de la 2.1.1

- **Enciende el PC desde el móvil**: con el PC apagado, abre la app en la WiFi de casa y toca el botón de encender
  junto a tu PC. Hace falta preparar el PC una vez (cable de red, un botón en Dispositivos y una opción de la BIOS) y
  la app del móvil 2.1.0, que tu PC te ofrecerá al abrirla. Ver
  [Encender el PC desde el móvil](#encender-el-pc-desde-el-móvil).

### Novedades de la 2.1 (versión de prueba)

- **Modo Jugador de Minecraft**: el bot **juega solo a Bedwars**, partida tras partida, en tu servidor, en
  Universocraft o en Hypixel. Tapa su cama, compra en la tienda, hace puentes (también **godbridge**), pelea, rompe
  camas y va a por la victoria. Lo manejas desde la nueva sección **Minecraft** del PC o del móvil, con avisos en el
  móvil cuando gana, pierde o le banean. Está afinado para la **1.8.8**. Es una versión de prueba: Skywars y las
  partidas en equipo llegarán más adelante. Ver [Minecraft › Modo Jugador](#opción-c-modo-jugador-juega-solo-a-bedwars-versión-de-prueba).

### Novedades de la 2.0

- **Una sola app**, con diseño nuevo (oscuro, limpio y rápido) en el PC y en el móvil.
- **Entra desde cualquier red**: en casa por la WiFi y fuera con datos, sin configurar nada.
- **Pantalla remota** en vídeo fluido: tocas y hace clic, teclado del móvil con barra de teclas especiales, sonido del PC.
- **App de Android 2.0**: se vincula con un QR una vez y se abre con tu huella.
- **Extras**: avisos en el móvil, órdenes por voz, pasar archivos (y *Compartir › Enviar a mi PC*), portapapeles
  compartido, botones rápidos, tareas programadas y macros.
- Entrar desde el **navegador de otro ordenador**, como WhatsApp Web.

---

## 1. Requisitos

- Windows 10 u 11 con Internet para la instalación (también funciona en Linux y macOS con los comandos del apartado 10).
- Para la app del móvil: Android 7 o más nuevo.
- Tarjeta gráfica con **8 GB de VRAM o más** (NVIDIA recomendada; AMD también funciona con Ollama). Con menos también va, pero más lento.
- 16 GB de RAM recomendados.

## 2. Instalación (un solo doble clic)

1. Descomprime el zip donde quieras (por ejemplo `D:\PilotoPC`).
2. Haz **doble clic en `INSTALAR.bat`**. Si Windows dice *"Windows protegió tu PC"*, pulsa **Más información →
   Ejecutar de todas formas** (sale con cualquier programa descargado). Si pregunta *"¿Quieres permitir que esta
   aplicación haga cambios?"*, pulsa **Sí**.
3. Espera. El instalador lo hace todo solo:
   - instala lo que te falte: **Python**, **Ollama** (el motor de IA) y **Node.js** (para el bot de Minecraft);
   - prepara la app y el navegador que usa;
   - **mide la memoria de tu tarjeta gráfica y elige el modelo de IA adecuado** (y lo descarga: varios GB);
   - crea el icono **PilotoPC** en el Escritorio y en el menú Inicio;
   - y abre la app.
4. A partir de ahí, ábrela siempre con el **icono del Escritorio**.

**¿Ya tenías PilotoPC 1.x?** No hace falta instalar nada: se actualiza sola a la 2.0 (apartado 7) y conserva tus
ajustes, tareas, resultados y el modelo. Solo la app del móvil hay que cambiarla una vez (apartado 6).

Verás que la IA está **lista** con el modelo elegido. PilotoPC enciende la IA él solo, escondida (ya no verás el icono
ni la ventana de Ollama), y la apaga al salir; si falta el modelo, lo descarga solo. Si algo fallara al abrir, usa `INICIAR_CON_CONSOLA.bat` para ver
el error. Si alguna vez quieres reinstalar o reparar, vuelve a ejecutar `INSTALAR.bat` (no borra tus ajustes ni tareas).

## 3. Qué modelo usar según tu gráfica

| VRAM de tu gráfica | Modelo recomendado (Ajustes → Modelo) | Descarga aprox. |
|---|---|---|
| 6-8 GB | `qwen3-vl:4b` | ~3,5 GB |
| 8-12 GB | `qwen3-vl:8b` **(predeterminado)** | ~6 GB |
| 16 GB | `qwen3-vl:8b` y, para ir más rápido en Navegador/Minecraft, `qwen3:8b` como "modelo solo texto" | ~6 + 5 GB |
| 24 GB o más | `qwen3-vl:30b` | ~20 GB |

- Puedes probar otros modelos de Ollama con visión (por ejemplo `qwen2.5vl:7b` o `gemma3:12b`). La opción
  **Coordenadas = auto** ya ajusta el modo correcto para Qwen3-VL (0-1000) y Qwen2.5-VL (píxeles).
- Si prefieres **LM Studio**, **llama.cpp**, **vLLM** o **Jan**, en Ajustes elige *Servidor = openai* y pon su dirección
  (LM Studio: `http://localhost:1234`).
- Un modelo local de 8B es listo pero no tanto como los grandes modelos de pago: si una tarea es larga, **divídela en
  pasos claros** ("entra en X", "busca Y", "anota Z").

## 4. Cómo se usa

1. En **Inicio** elige el modo (Escritorio, Navegador o Minecraft).
2. Escribe la instrucción (o díctala con el micrófono), por ejemplo:
   - *Navegador:* «Entra en YouTube, busca "música lo-fi" y pon el primer vídeo».
   - *Navegador:* «Entra en https://ejemplo.com/encuesta, responde "Sí" a todo y envíala».
   - *Escritorio:* «Abre el Bloc de notas y escribe una lista de la compra con 5 cosas».
   - *Minecraft:* «Consigue 10 troncos, craftea una mesa de trabajo y ven hasta mí».
3. Si quieres, ajusta **cuántas veces** repetirla (0 = sin fin, hasta que la pares) y **cada cuánto**.
   En el texto puedes usar `{n}` y se cambiará por el número de repetición.
4. Pulsa **Ejecutar**. Verás en directo lo que piensa (💭) y lo que hace (▶).
5. **Para pararlo**: botón **Detener**, tecla **F12** (funciona aunque la ventana esté minimizada) o lleva el
   ratón a la **esquina superior izquierda** de la pantalla (parada de emergencia en el modo Escritorio).

Más cosas útiles:

- **Tareas**: *Guardadas* (las que repites a menudo, con un clic), *Programadas* (cada día, cada semana, cada X
  minutos, al encender el PC…) y *Macros* (graba lo que haces con el ratón y el teclado y repítelo).
- **Botones rápidos** en Inicio: bloquear, apagar, volumen, multimedia, abrir programas, tus tareas y macros.
- **Resultados**: los datos que la IA "anota" (precios, titulares, respuestas…). También en la carpeta `resultados`.
- **Archivos**: explora y pasa archivos entre el PC y tus dispositivos.
- **Navegador con tu sesión**: el navegador de PilotoPC tiene su propio perfil. La primera vez inicia sesión a mano en
  las webs que necesites; las siguientes veces ya estarás dentro.
- **Cerrar la ventana no apaga PilotoPC**: sigue junto al reloj para que el móvil pueda usarlo. Para cerrarlo del todo:
  clic derecho en el icono › *Salir de PilotoPC*. Se abre solo (minimizado) al encender el PC; se cambia en
  Ajustes › General.

## 5. Minecraft

### Opción A: bot en tu mundo (recomendada)

Un jugador extra llamado `PilotoBot` entra en tu partida. Tú sigues jugando normal y le das órdenes.

1. Abre tu mundo y pulsa **Esc → Abrir en LAN → Iniciar mundo en LAN**.
2. En PilotoPC, pestaña ⛏️ Minecraft, escribe **tu nombre** del juego en "Tu nombre" (así solo te obedece a ti).
   No hace falta copiar el puerto: PilotoPC **encuentra tu mundo LAN solo** al pulsar Ejecutar.
3. Deja marcada **Escuchar órdenes del chat** y pulsa **▶ Ejecutar** (la instrucción puede ir vacía).
4. En el juego, abre el chat (**T**) y escribe órdenes empezando por `bot`:
   - `bot ven aquí` · `bot sígueme` · `bot para`
   - `bot trae 10 troncos` · `bot hazme un pico de piedra` · `bot mata a ese zombi`
   - `bot guarda todo en el cofre` · `bot dame la mesa de trabajo`

   También le puedes mandar un mensaje privado: `/msg PilotoBot ven aquí`.

**Importante sobre "Abrir en LAN":** en el Minecraft normal, los mundos en LAN exigen cuentas oficiales, así que el
bot (que usa cuenta *offline*) puede ser expulsado con "Failed to verify username". Soluciones, de más fácil a menos:

- Instala un mod que permita desactivar el "modo online" al abrir en LAN, por ejemplo **LAN World Plug-n-Play**
  (Fabric/Forge) o **Custom LAN** (Fabric), y desactiva *Online Mode* al abrir el mundo.
- O crea un **servidor local** (vanilla, Paper o Fabric) con `online-mode=false` en `server.properties`, entra tú
  en `localhost` y pon en PilotoPC *Servidor = localhost* y *Puerto = 25565*.
- O usa una **segunda cuenta** de Minecraft para el bot: elige *Cuenta = microsoft* y, al conectar, sigue el enlace y
  el código que aparecen en el registro.

**Versiones:** el bot usa *mineflayer*, que a fecha de esta versión funciona con Minecraft Java **1.8 a 1.21.11 y 26.1**.
La versión se detecta sola ("auto"). Si tu juego es más nuevo, actualiza el bot con `npm update` dentro de la carpeta
`minecraft_bot` o juega en una versión soportada. **No funciona en Minecraft Bedrock**.

Lo que sabe hacer el bot: ir a coordenadas o hasta ti, seguirte, recolectar bloques (madera, piedra, menas…),
picar, colocar bloques, craftear (usa o coloca una mesa de trabajo), fundir en horno, equiparse, atacar, comer,
darte objetos, guardar/sacar de cofres, dormir y hablar por el chat. La IA combina esas acciones para cumplir
órdenes más grandes ("hazme un pico de hierro" → madera → pico de madera → piedra → horno → hierro…).

### Opción B: controlar tu propio personaje (experimental)

Elige **Controlar mi personaje (pantalla)**. La IA mira la pantalla y pulsa teclas y mueve el ratón como tú. Es más
lento y menos preciso que el bot, pero no necesita LAN ni mods. Pon Minecraft en **modo ventana**, pulsa Ejecutar y
vuelve al juego en menos de 3 segundos. F12 lo para.

### Opción C: modo Jugador (juega solo a Bedwars) · versión de prueba

En la sección **Minecraft** de PilotoPC (en el móvil, dentro de **Más**):

1. Elige el **servidor**: *Mi servidor* (escribe la dirección y el puerto), *Universocraft* o *Hypixel*.
2. Pon el **nombre del bot** y el tipo de **cuenta**: *No premium* o *Microsoft*. Hypixel solo deja entrar con cuenta
   de Microsoft: la primera vez, PilotoPC te enseña un **código** (también te llega al móvil); abre
   `microsoft.com/link`, entra con la cuenta **del bot** y escríbelo. Después ya no lo vuelve a pedir.
3. Si quieres, escribe **tu nombre en el juego**: así le puedes dar órdenes por el chat («defiende», «ataca rojo»,
   «ven», «agresivo»…) y meterlo en tu party (*Jugar contigo en party*).
4. Elige **cuántas partidas** (0 = sin parar) y pulsa **Empezar a jugar**.

Mientras juega ves lo que hace, su vida, su equipo y su inventario, y lo que va pasando. Puedes cambiar el **estilo**
en plena partida: *Agresivo* (rush a las camas), *Equilibrado*, *Defensivo* o *Adaptativo*, que prueba los tres y
**aprende cuál le hace ganar más** en cada servidor. También eliges cómo hace los **puentes** (godbridge, rápido o
seguro). Con **Pausa** se queda en el lobby al acabar la partida; con **Parar al acabar la partida** termina la que
está jugando; **Parar ya** lo saca del servidor al momento.

> ⚠️ **Usa una cuenta aparte, nunca la tuya.** Hypixel, Universocraft y casi todos los servidores públicos prohíben
> los bots y pueden banear la cuenta. El bot juega con límites de persona normal (alcance, clics por segundo,
> velocidad al girar) y no usa trampas, pero sigue siendo un bot. Si le banean o le echan por bot, se para y te avisa.

## 6. Desde el móvil y desde otro ordenador (desde cualquier red)

### Activarlo (una vez)

En PilotoPC abre **Dispositivos** y enciende **Acceso desde el móvil** (también está en el icono junto al reloj). Si
Windows pregunta, permite el acceso en **Redes privadas**. PilotoPC abre solo un **túnel seguro** escondido (no hace
falta cuenta, ni abrir puertos en el router, ni Tailscale): así el móvil entra **en casa por la WiFi y fuera de casa
con datos o cualquier otra WiFi**, sin que tengas que hacer nada.

### App de Android (recomendada)

1. **Instálala**: en el móvil, con la misma WiFi que el PC, abre en Chrome la dirección que ves en Dispositivos (por
   ejemplo `http://192.168.1.50:8765`) y pulsa **¿Es tu móvil? Usa la app PilotoPC**. También está en
   https://github.com/alejandrocastrobcn/PilotoPC/raw/main/movil/PilotoPC.apk. La primera vez Android te pedirá
   permitir instalar apps desde el navegador.
2. **Vincúlala**: en el PC, Dispositivos › **Vincular un móvil** enseña un QR. En la app pulsa **Escanear el código**.
   Sin cámara: *¿Sin cámara? Usa el código de 8 letras* (la app busca tu PC en la WiFi y escribes el código que sale
   debajo del QR).
3. Listo. Al abrir la app te pide la **huella** (o el PIN del móvil) y entra en tu PC sola, esté donde esté.

Qué puedes hacer desde la app:

- Dar órdenes a la IA (también **por voz**), lanzar tareas, ver el registro en directo y **detenerla**.
- **Pantalla remota**: ves el PC en vídeo fluido y lo manejas con el dedo: toca = clic, mantén y suelta = clic
  derecho, mantén y mueve = arrastrar, dos dedos = desplazar, pellizca = zoom, tres dedos = teclado (o modo
  *touchpad*, con puntero). **Teclado del móvil** para escribir en el PC (también dictando) y **barra de teclas
  especiales**: Ctrl, Alt, ⇧, ⊞, Esc, Tab, flechas, F1–F12, Copiar/Pegar, Alt+Tab, Administrador de tareas, volumen…
  Con varios monitores eliges cuál. Puedes oír el **sonido del PC** en el móvil.
- **Archivos**: explora las carpetas del PC, descarga y sube (las subidas grandes se reanudan si se corta). Desde
  cualquier app del móvil: *Compartir › Enviar a mi PC*. Y desde el PC: *Enviar al móvil*.
- **Portapapeles compartido**: copia en uno y pega en el otro (texto e imágenes).
- **Botones rápidos** (bloquear, apagar, volumen, multimedia, abrir programas, tus tareas y macros), **tareas
  programadas** (cada día, cada semana, al encender…) y **macros** grabadas en el PC o desde la pantalla remota.
- **Avisos** en el móvil aunque la app esté cerrada: tarea terminada o fallida, dispositivo nuevo, alguien viendo tu
  pantalla… (cifrados de punta a punta; se eligen en Ajustes › Avisos y voz).
- Varios PC: la app los recuerda y cambias de uno a otro.
- **Encender el PC** cuando está apagado, desde la WiFi de casa (ver abajo).

### Encender el PC desde el móvil

Con el PC **apagado**, el móvil le manda una señal por la WiFi de casa (*Wake-on-LAN*) y la tarjeta de red lo
enciende. PilotoPC se abre solo al arrancar y la app entra en cuanto está listo (suele tardar de 30 segundos a 2 minutos).

Prepáralo una vez:

1. **Cable de red** del PC al router. Por WiFi, con el PC apagado, casi nunca funciona.
2. En el PC: **Dispositivos › Encender el PC desde el móvil**. Te dice qué falta. Pulsa **Preparar Windows** y acepta
   el permiso de administrador: activa el encendido por red de la tarjeta y quita el *Inicio rápido* de Windows (con
   él, «Apagar» deja el PC medio dormido y la tarjeta no lo despierta).
3. **BIOS** (una vez, a mano): activa *Wake on LAN* (o *Power On By PCI-E*, *Resume by PCI-E Device*…) y desactiva
   *ErP* / *Deep Sleep*. En la misma pantalla pulsa **Cómo** para ver los pasos según la marca.
4. **Contraseña al arrancar**: PilotoPC se abre al entrar en tu cuenta. Si Windows te pide contraseña o PIN al
   encender, el PC arrancará pero el móvil no podrá entrar hasta que alguien la ponga. Para que entre solo, usa
   *Autologon* de Microsoft (en la misma pantalla, **Cómo**). Ojo: así cualquiera que encienda el PC entra en tu cuenta.
5. Abre la app del móvil (2.1.0 o más nueva) una vez **con el PC encendido**: así aprende a encenderlo.

Para usarlo: apaga el PC (*Inicio › Apagar*). En la app, en la lista de tus PC, toca el botón de encender (⏻) junto
al PC, o *⋯ › Encender*. Si el PC no responde al entrar, la app también te ofrece **Encender**.

Funciona con el móvil **en la WiFi de casa**. Desde fuera no: con el PC apagado no hay nadie en casa que reciba la señal.

**¿Tenías la app 1.x?** Cuando tu PC se actualice a la 2.0, la app vieja te dirá *Tu PC ya tiene PilotoPC 2.0*:
pulsa **Descargar la app**, instálala encima y vincúlala con el QR (una vez).

### Manejar el móvil desde el PC

Al revés que la pantalla remota: en el PC ves el **móvil** y lo usas con el ratón y el teclado. Va por la misma
conexión que la app (WiFi de casa o desde fuera), sin cables ni programas extra.

Prepáralo una vez:

1. Instala la app del móvil **2.2.0 o más nueva** (al abrirla, tu PC te la ofrece) y que esté vinculada con el PC.
2. **Deja que el PC toque** (sin esto solo puedes mirar y subir o bajar el volumen). En el móvil:
   *Ajustes › Accesibilidad › Apps instaladas* (o *Servicios instalados*) › **PilotoPC · manejar desde el PC** ›
   Activar. La propia app te lleva ahí con el botón **Abrir Accesibilidad**.
   - **Android 13 o más nuevo**: si sale *Ajuste restringido* y no te deja activarlo, ve a *Ajustes › Aplicaciones ›
     PilotoPC*, toca **⋮** (arriba a la derecha) › **Permitir ajustes restringidos**, confirma con tu huella o PIN y
     vuelve a activarlo. Pasa con todas las apps instaladas fuera de Google Play; la app tiene un botón **Abrir
     información de la app** que te deja en esa pantalla.

Para usarlo:

1. En el PC abre **Móvil** (en la barra de la izquierda) y elige tu teléfono.
2. Al móvil le llega un aviso: tócalo, o con la app abierta pulsa **Permitir**. También puedes empezar tú desde el
   móvil: *Más › Compartir pantalla con el PC*.
3. Android pregunta si quieres compartir la pantalla: acepta (**Toda la pantalla**, si te deja elegir). Lo pregunta
   cada vez, por seguridad.
4. Ya está: en el PC ves el móvil y lo manejas.

| En el PC | En el móvil |
|---|---|
| Clic | Tocar |
| Mantener pulsado | Pulsación larga |
| Arrastrar | Deslizar |
| Rueda del ratón | Desplazar arriba / abajo |
| Ctrl + rueda | Zoom (pellizcar) |
| Clic derecho · Esc | Atrás |
| Clic con la rueda | Inicio |
| Escribir | Escribe en el campo que esté tocado (con tildes, ñ y emojis) |
| Ctrl+V | Pega en el móvil lo que tienes copiado en el PC |
| Ctrl+C · Ctrl+X · Ctrl+A | Copiar, cortar y seleccionar todo en el móvil |

A la derecha tienes *Notificaciones*, *Ajustes rápidos*, volumen, *Encender pantalla*, *Bloquear*, *Captura en el
móvil* y *Apagar*. Arriba: calidad (*Auto*, *Alta*, *Media*, *Baja*), un botón para escribir textos largos, guardar
una captura en el PC y **dejar de compartir**.

Para cortar: **Dejar de compartir** en el PC, o en el móvil desde la notificación de PilotoPC o el botón de la app.
Mientras compartes, Android enseña su aviso de pantalla compartida.

Si algo no va:

- **«Solo mirar»** (sale una banda arriba): falta el paso 2 de la preparación. El botón de la banda lo abre en el móvil.
- **No llega el aviso al móvil**: abre la app PilotoPC en el móvil; el PC lo vuelve a pedir solo.
- **Se ve negro**: algunas apps (bancos, vídeo de pago) no dejan que se vea su pantalla. Es normal.
- **Algunos móviles cortan apps en segundo plano** (Xiaomi, Huawei, Samsung…): en *Ajustes › Aplicaciones ›
  PilotoPC › Batería*, elige *Sin restricciones*.

### Desde el navegador de otro ordenador

1. En el otro ordenador abre **https://alejandrocastrobcn.github.io/PilotoPC/** (sale un QR).
2. En tu móvil: PilotoPC › Dispositivos › **Abrir en otro ordenador** y escanea ese QR.
3. El otro ordenador entra en tu PC (como WhatsApp Web). Una vez al día te pide el **PIN** del PC (lo ves en
   Dispositivos › *PIN para navegadores*). Si no marcas *Recordar*, la sesión se borra al cerrar la pestaña.

En la misma WiFi también vale abrir `http://IP-DEL-PC:8765` y usar Dispositivos › **Vincular un navegador**.
iPhone no tiene app: puede entrar como «otro ordenador».

### Seguridad

- Solo entra lo que **tú vinculas** (QR o código de un solo uso, caduca a los 5 minutos). Cada dispositivo tiene su
  propia llave: en Dispositivos ves cuáles hay, cuándo se conectaron, y puedes **desvincular** uno o todos.
- La app guarda las llaves cifradas en el móvil y pide la huella al abrirla (y si la dejas un minuto en segundo plano).
- **Manejar el móvil desde el PC** solo empieza cuando **tú lo aceptas en el móvil** (Android lo pregunta cada vez) y lo
  cortas cuando quieras. Solo lo puede pedir un PC vinculado a ese móvil, y la imagen va directa del móvil a tu PC: no
  se guarda en ningún sitio.
- Por Internet todo va cifrado (HTTPS). La dirección del túnel se publica cifrada; nadie puede leerla sin tu QR.
- 20 intentos fallidos en 10 minutos desde un sitio → bloqueado 15 minutos. Lo ves en Dispositivos › Actividad.
- En Ajustes › *Acceso remoto* y › *Archivos y portapapeles* decides qué se permite (ver la pantalla, controlar,
  archivos, portapapeles) y si el PC avisa mientras alguien lo ve. Mientras **Acceso desde el móvil** esté apagado, no entra nadie.
- No se puede ver ni manejar la ventana de «¿Permitir cambios?» de Windows (UAC) ni la pantalla de bloqueo.

## 7. Actualizaciones automáticas

PilotoPC se actualiza solo desde el repositorio de GitHub `alejandrocastrobcn/PilotoPC` (ya viene configurado):

1. No tienes que hacer nada. Si algún día cambias de repositorio, cámbialo en **Ajustes › Actualizaciones**.
2. Al abrir la app y luego **cada 30 minutos** mientras está abierta, mira si hay una versión nueva en GitHub. Si la hay,
   se descarga, se instala y PilotoPC se reinicia solo (nunca en mitad de una tarea: espera a que termine).
   La app del móvil se reconecta sola. Si el PC trae una versión nueva de la app, la app te ofrece actualizarla.
   Verás en el registro: «PilotoPC se ha actualizado de la versión X a la Y».
3. **Nunca se tocan tus datos**: ajustes, tareas, resultados, registros, sesiones del navegador ni el modelo de IA.
   Antes de cambiar nada se guarda una copia de los archivos anteriores en `.copia_seguridad` (las 5 últimas).

También puedes forzarlo con **Buscar ahora** (Ajustes › Acerca de), o desactivar *Automáticas* si prefieres
decidir tú. El repositorio debe ser **público** para que la app pueda descargar sin contraseña (el código no contiene
nada tuyo: tus datos se quedan en tu PC).

## 8. Problemas frecuentes

**Primero abre Ajustes › Diagnóstico** (también desde el móvil). Revisa la IA, el navegador, la pantalla, Minecraft,
el acceso desde el móvil, el espacio en disco, el tipo de red de Windows, el Firewall y el inicio con Windows, y te dice qué hacer con lo
que falle. También se ejecuta solo después de cada actualización. El informe queda
en `registros\diagnostico.json`.

| Problema | Solución |
|---|---|
| "Ollama no responde" | PilotoPC enciende la IA él solo. Si no puede, vuelve a ejecutar `INSTALAR.bat` (no borra nada). |
| Va muy lento o «se queda pensando» | Desde la 1.4.2 PilotoPC lo mide solo: en cada paso lento verás «⏱ Este paso tardó… (cargar · leer · razonar y escribir)». Si la IA **razona por dentro** antes de cada paso, cambia sola a la versión *instruct* del modelo (la descarga una vez); si **no cabe entera en la gráfica**, baja el contexto a 8192. Pulsa 🩺 para comprobarlo en 10 s. Si aun así va lento: cierra juegos que ocupen la gráfica o usa un modelo más pequeño. |
| En Escritorio hace clic en sitios equivocados | Prueba *Coordenadas* = `norm1000` o `pixel` en Ajustes, activa *Cuadrícula*, o usa el modo Navegador si es una web. |
| Abre Google pero no busca nada | Si la tarea nombra una web («entra en Google…», «abre marca.com…») la abre directamente, sin esperar a la IA. Desde la 1.4.1 PilotoPC cierra solo los avisos de cookies («Antes de ir a Google»: pulsa *Rechazar todo*) y, si Intro no envía la búsqueda, la envía él. Si prefieres decidir tú, desactiva `cerrar_cookies` en `config.json` (apartado `navegador`). |
| No se detiene | Desde la 1.4.1, **Detener** (o F12) corta al momento aunque la IA esté pensando, y cierra el navegador. Mientras la IA piensa verás «⏳ La IA sigue pensando…» cada 15 s. |
| El modelo "se lía" | Escribe instrucciones más concretas y por pasos. Sube *Máx. pasos* si se queda a medias. |
| El bot no entra en el mundo | Mira el registro: "ECONNREFUSED" = puerto mal o mundo no abierto en LAN; "Failed to verify username" = mira el apartado 5. |
| El bot no obedece al chat | Revisa que "Tu nombre" sea exactamente tu nick y que empieces con el prefijo (`bot ...`). |
| El móvil no conecta | En Dispositivos, *Acceso desde el móvil* encendido y el PC con PilotoPC abierto (junto al reloj). En casa: permite Python en el Firewall de Windows (Redes privadas). Fuera de casa: mira en Dispositivos que *Cualquier red* diga *Disponible* (si no, *Reintentar ya*). La app reintenta sola y te dice qué pasa. |
| La app pide vincular otra vez | Se desvinculó ese móvil en el PC (o «Desvincular todos»). Vuelve a escanear el QR de Dispositivos › Vincular un móvil. |
| La huella no aparece | Necesita un bloqueo de pantalla (PIN, patrón o huella) en el móvil. Se puede desactivar en Ajustes › Esta app. |
| El disco C: está lleno («No queda espacio en el disco») | Lleva PilotoPC y la IA a otro disco con **`MOVER_A_OTRO_DISCO.bat`** (aquí debajo). |
| Error al abrir la app | Abre `INICIAR_CON_CONSOLA.bat` y mira `registros\errores.log`. |

### Pasar PilotoPC a otro disco (si el C: está lleno)

Lo que más ocupa son los **modelos de IA** (varios GB) y el navegador de PilotoPC. Para llevarlo todo al disco D:

1. Haz **doble clic en `MOVER_A_OTRO_DISCO.bat`**, dentro de la carpeta de PilotoPC. Si Windows dice *"Windows
   protegió tu PC"*: **Más información → Ejecutar de todas formas**.
2. Te enseña qué va a mover y cuánto ocupa. Escribe **S** y pulsa Intro.
3. Espera (los modelos tardan unos minutos). Al acabar, PilotoPC se abre solo desde el disco nuevo.

Mueve PilotoPC entero (con tus ajustes, tareas, dispositivos vinculados y su Python), los modelos de IA (a
`D:\Ollama\models`) y el navegador de PilotoPC (a `D:\ms-playwright`), y borra descargas temporales que ya no
hacen falta (cachés de Python y Node.js). **Primero copia, comprueba que todo llegó bien y solo entonces borra lo
del C:**; si algo falla, deja lo original donde estaba.
También arregla los iconos del Escritorio y del menú Inicio y el inicio con Windows. No toca los programas Ollama,
Python ni Node.js ni tus archivos personales. Se puede repetir sin miedo: lo que ya está en D: no lo vuelve a mover.

- ¿No tienes disco D:? Usa el otro disco que tengas (si hay varios, te pregunta cuál). ¿Prefieres otro aunque
  tengas D:? Ábrelo desde una ventana de comandos con la letra detrás: `MOVER_A_OTRO_DISCO.bat E:`.
- ¿No tienes el archivo (el C: estaba tan lleno que PilotoPC no pudo actualizarse)? Abre
  <https://github.com/alejandrocastrobcn/PilotoPC/blob/main/MOVER_A_OTRO_DISCO.bat>, pulsa **Download raw file**
  (el icono de la flecha hacia abajo) y haz doble clic en el archivo descargado: busca solo dónde está PilotoPC.

## 9. Archivos y carpetas

- `config.json`: tus ajustes (se crea solo). `tareas.json`: tus tareas guardadas.
- `resultados/`: datos obtenidos en cada ejecución. `registros/`: historial diario y errores.
- `perfil_navegador/`: cookies y sesiones del navegador de PilotoPC (**no lo compartas**).
- `minecraft_bot/`: el bot de Minecraft (Node.js).
- `datos/`: dispositivos vinculados (llaves guardadas con hash), avisos, macros, programadas y ajustes del acceso
  remoto (**no lo compartas**). `motor/`: el conector del túnel.
- `movil/PilotoPC.apk`: la app de Android que tu PC ofrece a tus móviles.
- `MOVER_A_OTRO_DISCO.bat`: lleva PilotoPC y la IA a otro disco (apartado 8).

## 10. Línea de comandos (opcional)

```bat
.venv\Scripts\python pilotopc.py --comprobar
.venv\Scripts\python pilotopc.py --modo navegador -i "Busca el tiempo en Madrid y anótalo"
.venv\Scripts\python pilotopc.py --modo escritorio -i "Abre la calculadora" --repetir 3 --intervalo 10
.venv\Scripts\python pilotopc.py --tarea "Ejemplo · Buscar el tiempo"
.venv\Scripts\python pilotopc.py --modo minecraft --escuchar
.venv\Scripts\python pilotopc.py --remoto        (solo el acceso desde el móvil, sin ventana)
.venv\Scripts\python pilotopc.py --actualizar    (busca e instala la última versión de GitHub)
```

En Linux/macOS: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m playwright install chromium`,
`cd minecraft_bot && npm install`, y luego `.venv/bin/python pilotopc.py`.

## 11. Úsalo con cabeza

PilotoPC hace lo que le pides con **tu** ratón, **tu** teclado y **tus** sesiones. Prueba las tareas nuevas con
*Simular* o vigilándolas la primera vez, no le pidas que compre o borre cosas sin supervisión, y respeta las normas de
las webs y servidores que uses (muchas webs y servidores prohíben bots y automatizaciones).
