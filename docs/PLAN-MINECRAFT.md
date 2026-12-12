# PilotoPC 2.1 «Minecraft Pro» — plan de trabajo

Rama de trabajo: `mc`. El PC del usuario sigue `main` (2.0.x) y recibe la 2.1 al terminar y probarla.

Objetivo: el bot de Minecraft juega **solo** a **Bedwars y Skywars** en servidores públicos y propios, como
una persona: entra al servidor, elige el minijuego, reconoce si es Bedwars o Skywars, pelea, compra,
puentea, defiende y ataca camas, encadena partidas, aprende de cada una y se puede ver y manejar desde el
PC y el móvil.

## Decisiones del usuario (no re-preguntar)

| Tema | Decisión |
|---|---|
| Servidores | **Hypixel**, **Universocraft** y **servidor propio/de amigos** (y cualquier otro configurable) |
| Cuenta | **Cuenta aparte** solo para el bot (avisado: Hypixel y Universocraft prohíben bots y pueden banearla) |
| Edición | **Java Edition** |
| Minijuegos | **Solo Bedwars y Skywars** |
| Modalidades | **Solo, Dobles, Tríos y Cuartetos, y contigo en su equipo** (party) |
| Estilo | **Adaptativo** por defecto, conservando **Agresivo / Defensivo / Equilibrado** para cambiar cuando quiera |
| Chat | **Conversa con la IA** (como una persona; idioma del servidor) |
| Ver y mandar | **Vista 3D en directo** (PC y móvil) · **Estadísticas** · **Avisos al móvil** · **Mando desde el móvil** · ver lo que pasa **también en el PC** |
| Duración | **Todas**: sin parar, N partidas o por horario (el usuario elige cada vez) |
| Aprender | **Sí, de cada partida** (todo guardado en el PC) |
| IA | **Mezcla**: reflejos programados para pelear/puentear; la IA decide estrategia y chat cada pocos segundos |

## Juego limpio (siempre)

Sin hacks: alcance ≤ 3 bloques, clics por segundo de persona (7–11, irregulares), giro de cámara con
velocidad limitada, **solo ataca lo que ve** (línea de visión), nada de volar, correr de más ni atravesar
paredes. No se programa nada para engañar al anticheat: si un servidor prohíbe bots, el riesgo de ban existe
(por eso cuenta aparte). Si le banean o le echan, para y avisa.

## Arquitectura

```
minecraft_bot/ (Node 22, mineflayer)
 ├─ bot.js              modo «Mi mundo» (lo de siempre: órdenes por chat/IA) + arranque del modo «Jugador»
 └─ pro/
     ├─ jugador.js      bucle del modo Jugador: conectar → ir al minijuego → jugar → repetir; puente HTTP
     ├─ conexion.js     perfiles de servidor, cuenta Microsoft (código en microsoft.com/link), no premium
     │                  (/register y /login), reconexión, expulsiones y bans
     ├─ servidores.js   perfiles: hypixel, universocraft, propio (comando/selector/NPC configurables)
     ├─ menus.js        menús de cofre (tienda, selector): buscar por nombre, leer coste del lore, clic
     ├─ deteccion.js    ¿lobby, cola, jaula, partida, muerto, espectador, fin? ¿Bedwars o Skywars?
     │                  (marcador lateral, títulos, chat, tablist y el propio mapa)
     ├─ mapa.js         equipo y color, cama propia y rivales, generadores, tiendas, islas, vacío, cofres
     ├─ movimiento.js   caminos seguros sobre el vacío, puentes, subir en pilar, «clutch» al caer
     ├─ combate.js      PvP: objetivo, puntería limitada, CPS humanos, w-tap, strafe, críticos, arco,
     │                  manzanas, bolas de fuego, empujar al vacío y no caerse (1.8 y 1.9+)
     ├─ bedwars.js      fases, compras, mejoras, defensa de cama, rush, diamantes/esmeraldas, equipo
     ├─ skywars.js      jaula, saqueo, equipo, puente al centro/islas, pelea, final
     ├─ estilos.js      adaptativo / agresivo / defensivo / equilibrado (parámetros de las fases)
     ├─ diario.js       registro de cada partida (eventos, decisiones, resultado) y de lo NO reconocido
     └─ visor.js        vista 3D (prismarine-viewer) en 127.0.0.1, la sirve PilotoPC con su login

piloto/ (Python)
 ├─ minecraft_pro.py    sesión del Jugador: arrancar/parar, duración (sin parar / N / horario), eventos,
 │                      estadísticas (datos/minecraft/), aprendizaje, avisos al móvil
 ├─ mc_ia.py            estratega (cada pocos s elige plan entre opciones), conversación en el chat,
 │                      reflexión al acabar cada partida → lecciones por mapa y modo
 └─ servidor/rutas      /api/minecraft/* + /mc/visor/ (proxy con auth, también por el túnel)

interfaz/ (Svelte)     vista «Minecraft»: mando (servidor, juego, modalidad, estilo, duración), estado en
                        directo, vista 3D, mapa táctico, chat, estadísticas, cuentas. PC y móvil.
```

### Por qué así

- **La IA no pelea**: un modelo local tarda 1–5 s por respuesta; una pelea se decide en décimas. Los
  reflejos (combate, puente, no caerse) van en Node a 20 ticks/s; la IA elige el plan y habla.
- **Leer en vez de suponer**: tienda, menús y mensajes cambian entre servidores y versiones. El bot lee el
  menú (nombre + «Coste/Cost» del lore) y reconoce mensajes por patrones ES/EN; lo que no entiende lo apunta
  en el diario para ajustarlo.
- **Aprender de verdad, en pequeño**: por servidor × modo × mapa guarda resultados; el estilo adaptativo
  elige con muestreo de Thompson (gana más el que más gana, sin dejar de probar los otros); la IA resume
  lecciones («en este mapa el rojo rushea al minuto») que se le dan en la siguiente partida.

## Versiones

- **Foco: 1.8.8** (la de Hypixel/Universocraft para Bedwars y Skywars). Todo se prueba y se afina en 1.8.8.
- **1.9+ guardado, sin optimizar por ahora**: el combate respeta el enfriamiento del ataque y está probado en
  Paper 1.20.4 (`pruebas/minecraft/prueba_v19.js`); el resto (tiendas, menús, mapas de versiones nuevas) se
  dejará para más adelante.

## Fases (rama `mc`)

- [x] **M1 Base**: conexión pro (perfiles, Microsoft, no premium, reconexión, bans), menús, detección,
      modo Jugador con puente HTTP y eventos; **campo de pruebas** (Paper 1.8.8 real + plugin propio con
      lobby, selector, /play, Bedwars y Skywars al estilo Hypixel/Universocraft, ES y EN).
- [x] **M2 Movimiento y combate**: caminos seguros, puentes, pilar, clutch; PvP completo. Pruebas bot
      contra muñecos y bot contra bot en el servidor real.
      Resultado en el campo de pruebas: puentes rectos y diagonales 4/4 (~1 bloque/s, agachado en el borde),
      pilar 5/5, salvarse del vacío 11/12 con empujones de 0,55–0,93, duelos contra muñeco y bot contra bot
      terminados con ganador; 1.9+ (Paper 1.20.4) respeta el enfriamiento de la espada (≥ 625 ms).
      **Godbridge** (después de M2): de frente, ~77° hacia abajo, sin agacharse; pone cada bloque en la cara
      delantera del que pisa justo cuando la mira roza su borde (un clic por bloque, ≥ 2 ticks entre clics) y
      se agacha en el borde solo si el bloque no llega a tiempo. Los puentes van ahora por tramos rectos
      (en «L» si el destino está en diagonal). Modo por estilo: agresivo y equilibrado `god`, defensivo
      `rapido`; se fuerza con el ajuste `puente` (`god`, `rapido`, `seguro`); si el godbridge falla sigue con
      el seguro. Resultado: isla a isla de Bedwars (34 bloques) 4/4 en 9,3 s (seguro 25 s, rápido 19 s; antes
      42 s); recto + «L» 8/8.
- [ ] **M3 Bedwars**: tienda, mejoras, generadores, defensa, rush y romper camas, centro, equipos, party,
      estilos.
      Avance: partidas completas en solitario en el campo de pruebas (cama rota + muerte final + victoria):
      contra un muñeco con la cama tapada, victoria en 67 s; bot contra bot, victorias en 124 s y 69 s.
      Falta: mejoras de equipo, ir al centro (diamantes/esmeraldas), dobles/tríos/cuartetos con party.
- [ ] **M4 Skywars**: jaula, saqueo, mejor equipo, puentes, pelea, final, estilos.
- [ ] **M5 IA y aprendizaje**: estratega, conversación, diario, estadísticas, adaptativo que aprende.
- [ ] **M6 Interfaz**: vista Minecraft (mando, estado, 3D, mapa, chat, estadísticas, cuentas), móvil, avisos,
      programador, duración.
      Adelantado en la **2.1.0 (versión de prueba, solo Bedwars)**: sección Minecraft en el PC y el móvil (servidor,
      cuenta, Microsoft con código, estilo y puentes en vivo, pausa/parar, chat, lo que pasa, estadísticas y lo
      aprendido por estilo), avisos al móvil, y el estilo adaptativo por muestreo de Thompson (`piloto/extras/jugador.py`).
      Falta: vista 3D, mapa, programador y varias cuentas.
- [ ] **M7 Final**: torneos bot contra bot en el campo de pruebas, regresión 2.0, LEEME, versión 2.2.0
      (la 2.1.0 ya salió como prueba), actualización simulada 2.1 → 2.2, publicar.

## Cómo se prueba (sin el PC del usuario)

- Servidor **Paper 1.8.8 de verdad** (Java 8) en el contenedor: física, golpes, retroceso y vacío reales.
- Plugin propio `ArenaPrueba` (Java, Bukkit 1.8.8): lobby con brújula y NPC, `/play`, colas, mapas de
  Bedwars (4 islas, camas, generadores, tienda y mejoras con menús tipo Hypixel) y Skywars (jaulas, cofres,
  centro), marcador lateral, títulos y mensajes en inglés (perfil Hypixel) y español (perfil Universocraft).
- Rivales: muñecos programados y otras copias del bot (bot contra bot).
- **No se puede probar aquí** en Hypixel ni Universocraft (sin cuenta y la red no llega): los primeros
  partidos reales en el PC del usuario dejan un diario para afinar.
