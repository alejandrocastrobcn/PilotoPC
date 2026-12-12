'use strict'
/*
 * Modo Jugador de PilotoPC: el bot juega solo a Bedwars y Skywars.
 * Conectar → (registrarse) → ir al minijuego → jugar → apuntar el resultado → otra partida.
 * PilotoPC (Python) lo arranca con PILOTO_BOT_CONFIG (JSON) y habla con él por HTTP en 127.0.0.1.
 */
const http = require('http')
const path = require('path')
const crypto = require('crypto')
const { Movements } = require('mineflayer-pathfinder')
const { texto, norm, esperar, azar, evento, eventosDesde, log, Cancelado } = require('./util')
const { perfil: crearPerfil, P, MODOS, JUEGOS } = require('./servidores')
const conexion = require('./conexion')
const menus = require('./menus')
const { Detector } = require('./deteccion')
const { Diario } = require('./diario')

const cfg = Object.assign({
  servidor: 'propio', usuario: 'PilotoBot', juego: 'bedwars', modalidad: 'solo', insane: false,
  estilo: 'adaptativo', chat: 'ia', dueno: '', party: false, puerto_puente: 3002, partidas: 0,
  carpeta_datos: path.join(__dirname, '..', 'datos_jugador'), carpeta_auth: path.join(__dirname, '..', 'cache_auth')
}, JSON.parse(process.env.PILOTO_BOT_CONFIG || '{}'))

const perfil = crearPerfil(cfg)
const diario = new Diario(cfg.carpeta_datos)
const estado = {
  conectado: false, baneado: false, saliendo: false, pararTrasPartida: false, intentos: 0,
  partidasJugadas: 0, accion: 'arrancando', plan: null, ultimoError: '', ultimaExpulsion: null
}
let bot = null
let det = null
let cerebro = null
let tareaActual = null

// --------------------------------------------------------------- conexión ---
function conectar () {
  estado.intentos++
  bot = conexion.crear(cfg, perfil)
  det = new Detector(bot, diario)
  bot.once('spawn', () => {
    estado.conectado = true
    estado.intentos = 0
    const mov = new Movements(bot)
    mov.allowParkour = false        // nada de saltos arriesgados sobre el vacío
    mov.allowSprinting = true
    mov.canDig = false
    mov.allow1by1towers = false
    mov.scafoldingBlocks = []
    bot.pathfinder.setMovements(mov)
    bot.movimientosBase = mov
    log(`Dentro de ${perfil.nombre} · Minecraft ${bot.version}`)
    evento('conectado', { servidor: perfil.nombre, version: bot.version, usuario: bot.username })
  })
  // vigilante: si la física se para (chunk sin cargar bajo los pies...), se apunta por qué
  let ultimoTick = Date.now()
  bot.on('physicsTick', () => { ultimoTick = Date.now() })
  const vigilante = setInterval(() => {
    if (!estado.conectado || !bot.entity || Date.now() - ultimoTick < 2500) return
    const p = bot.entity.position
    log('DIAG física parada', JSON.stringify({ pos: p && p.floored(), col: p ? !!bot.world.getColumnAt(p) : null, bloque: p && bot.blockAt(p) ? bot.blockAt(p).name : null,
      vida: bot.health, vivo: bot.isAlive, modo: bot.game && bot.game.gameMode, fisica: bot.physicsEnabled, fase: det && det.fase }))
    ultimoTick = Date.now()
  }, 1000)
  bot.once('end', () => clearInterval(vigilante))
  bot.on('pro:auth', (tipo) => autenticar(tipo))
  bot.on('pro:party', (lider) => aceptarParty(lider))
  bot.on('pro:fase', (f, antes) => alCambiarFase(f, antes))
  bot.on('pro:chat', (c) => { if (cerebro && cerebro.alChat) cerebro.alChat(c) })
  bot.on('kicked', (r) => {
    const m = conexion.motivoExpulsion(r)
    estado.ultimaExpulsion = m
    log(`Me han echado del servidor (${m.tipo}): ${m.texto}`)
    evento('expulsado', { motivo: m.tipo, texto: m.texto })   // «tipo» ya es el del evento
    if (m.tipo === 'ban') estado.baneado = true
  })
  bot.on('error', (e) => { estado.ultimoError = e.message; log('Error de conexión:', e.message) })
  bot.on('end', (r) => {
    estado.conectado = false
    if (det) det.cerrar()
    if (cerebro && cerebro.parar) cerebro.parar('desconectado')
    log('Desconectado:', texto(r))
    if (estado.saliendo || estado.baneado) {
      if (estado.baneado) evento('detenido', { motivo: 'baneado' })
      return
    }
    const espera = [5, 10, 30, 60, 120][Math.min(4, estado.intentos)]
    log(`Vuelvo a intentarlo en ${espera} s…`)
    setTimeout(conectar, espera * 1000)
  })
}

async function autenticar (tipo) {
  if (estado.autenticando) return
  estado.autenticando = true
  await esperar(azar(1200, 2500))
  if (!cfg.clave) {   // primera vez en un servidor no premium: inventa una contraseña y se la pasa a PilotoPC para guardarla
    cfg.clave = crypto.randomBytes(9).toString('base64').replace(/[^A-Za-z0-9]/g, 'x')
    evento('clave_nueva', { clave: cfg.clave, servidor: perfil.nombre })
  }
  if (tipo === 'registro') bot.chat(`/register ${cfg.clave} ${cfg.clave}`)
  else bot.chat(`/login ${cfg.clave}`)
  log(tipo === 'registro' ? 'Me registro en el servidor.' : 'Inicio sesión en el servidor.')
  setTimeout(() => { estado.autenticando = false }, 6000)
}

async function aceptarParty (lider) {
  if (!lider) return
  const dueno = String(cfg.dueno || '').toLowerCase()
  if (!dueno || lider.toLowerCase() !== dueno) { log(`Invitación de party de ${lider}: no es mi dueño, la ignoro.`); return }
  await esperar(azar(800, 1800))
  bot.chat(perfil.party.replace('{lider}', lider))
  estado.enParty = true
  log(`Me uno a la party de ${lider}.`)
  evento('party_unido', { lider })
}

// ------------------------------------------------------------ el bucle ---
function alCambiarFase (f, antes) {
  log(`Fase: ${antes} → ${f}`)
  if (f === 'partida' && antes === 'espera') {
    diario.empezar({ juego: det.juego, servidor: perfil.nombre, modalidad: cfg.modalidad, estilo: cfg.estilo_partida || cfg.estilo })
    evento('partida_empieza', { juego: det.juego, modalidad: cfg.modalidad })
  }
  if (f === 'fin' || (f === 'espectador' && det.juego !== 'bedwars') || (f === 'espectador' && !det.camaViva)) registrarFin()
  if (cerebro && cerebro.alCambiarFase) cerebro.alCambiarFase(f, antes)
}

function registrarFin () {
  if (estado.registrada) return
  estado.registrada = true
  setTimeout(() => {   // espera un momento: el título de victoria/derrota llega a veces después
    const r = det.resultado || (det.fase === 'espectador' ? 'derrota' : null)
    const resumen = {
      resultado: r || 'desconocido', juego: det.juego, servidor: perfil.nombre, modalidad: cfg.modalidad,
      estilo: cfg.estilo_partida || cfg.estilo, equipo: det.equipo && det.equipo.color, stats: det.stats,
      duracion: det.inicio ? Math.round((Date.now() - det.inicio) / 1000) : 0
    }
    const p = diario.terminar(resumen)
    estado.partidasJugadas++
    evento('partida_fin', { ...resumen, diario: p ? undefined : null })
    log(`Partida terminada: ${resumen.resultado} (${resumen.stats.kills} kills, ${resumen.stats.finales} finales, ${resumen.stats.camas} camas)`)
    if (cfg.partidas && estado.partidasJugadas >= cfg.partidas) estado.pararTrasPartida = true
  }, 1500)
}

async function ciclo () {
  while (!estado.saliendo) {
    try {
      if (!estado.conectado || !det) { await esperar(1000); continue }
      const f = det.fase
      if (f === 'lobby') {
        estado.registrada = false
        if (estado.pararTrasPartida) { await salir('he jugado las partidas pedidas'); break }
        if (estado.pausado) { estado.accion = 'en pausa'; await esperar(1000); continue }
        if (cfg.party && cfg.dueno) { estado.accion = `esperando a ${cfg.dueno} (party)`; await moverseUnPoco(); await esperar(3000); continue }
        await entrarAJuego()
      } else if (f === 'espera') {
        estado.accion = 'esperando a que empiece la partida'
        await esperarFase((x) => x !== 'espera', 240000)
        if (det.fase === 'espera') { log('La partida no empieza: vuelvo al lobby.'); bot.chat(perfil.lobby); await esperar(4000) }
      } else if (f === 'partida' || f === 'muerto') {
        await jugarPartida()
      } else if (f === 'espectador' || f === 'fin') {
        estado.accion = f === 'fin' ? 'partida terminada' : 'eliminado: mirando'
        await esperar(azar(2500, 4500))
        if (det.fase === f && det.enLobbyPorObjetos()) { det.cambiar('lobby', 'selector en la mano'); continue }
        if (estado.pararTrasPartida) { bot.chat(perfil.lobby); await esperar(3000); await salir('he jugado las partidas pedidas'); break }
        if (det.fase === f && !(cfg.party && cfg.dueno)) await otraPartida()
        else await esperarFase((x) => x !== f, 20000)
      }
    } catch (e) {
      if (!(e instanceof Cancelado)) { log('Fallo en el bucle:', e.message); await esperar(2000) }
    }
  }
}

function esperarFase (prueba, ms) {
  return new Promise((resolve) => {
    if (prueba(det.fase)) return resolve(true)
    const t = setTimeout(() => { bot.removeListener('pro:fase', f); resolve(false) }, ms)
    function f (x) { if (prueba(x)) { clearTimeout(t); bot.removeListener('pro:fase', f); resolve(true) } }
    bot.on('pro:fase', f)
  })
}

async function moverseUnPoco () {
  if (!bot.entity || Math.random() > 0.3) return
  const yaw = bot.entity.yaw + azar(-1, 1)
  await bot.look(yaw, azar(-0.3, 0.3))
  if (Math.random() < 0.5) { bot.setControlState('jump', true); await esperar(300); bot.setControlState('jump', false) }
}

function juegoAhora () {
  if (cfg.juego === 'alternar') return estado.partidasJugadas % 2 === 0 ? 'bedwars' : 'skywars'
  return cfg.juego === 'skywars' ? 'skywars' : 'bedwars'
}

/** Ir al minijuego: comando del servidor, o el selector de juegos, o el NPC del lobby. */
async function entrarAJuego () {
  const juego = juegoAhora()
  const modo = cfg.modalidad || 'solo'
  estado.accion = `entrando a ${juego} (${modo})`
  await esperar(azar(1500, 3000))
  const intentos = []
  const cmd = perfil.comandos && perfil.comandos[juego] && (perfil.comandos[juego][modo + (cfg.insane && juego === 'skywars' ? '_insane' : '')] || perfil.comandos[juego][modo])
  if (cmd) intentos.push(['comando', () => { bot.chat(cmd) }])
  intentos.push(['selector', () => porMenu(juego, modo)])
  intentos.push(['npc', () => porNPC(juego, modo)])
  for (const [como, fn] of intentos) {
    if (det.fase !== 'lobby') return
    log(`Entro a ${juego} ${modo} (${como})…`)
    try { await fn() } catch (e) { log(`No pude con ${como}: ${e.message}`) }
    if (await esperarFase((x) => x !== 'lobby', 12000)) return
    menus.cerrar(bot)
  }
  diario.desconocido('entrar', `No encontré cómo entrar a ${juego} ${modo} en ${perfil.nombre}. Objetos: ` +
    bot.inventory.items().map((i) => menus.nombreItem(i)).join(', '))
  log('No he encontrado cómo entrar al minijuego; lo vuelvo a intentar en un rato.')
  await esperar(20000)
}

async function elegirEnVentana (win, juego, modo) {
  for (let paso = 0; paso < 4 && win; paso++) {
    const rJuego = JUEGOS[juego]
    const rModo = MODOS[modo]
    const insane = cfg.insane && juego === 'skywars'
    let x = menus.buscar(win, (i) => rModo.test(norm(i.nombre)) && (!insane || /insan/.test(norm(i.nombre))) && (paso > 0 || rJuego.test(norm(menus.tituloVentana(win) + ' ' + i.lore.join(' ')))))
    if (!x && paso > 0) x = menus.buscar(win, (i) => rModo.test(norm(i.nombre + ' ' + i.lore.join(' '))))
    if (x) { await menus.clic(bot, win, x.slot); return true }
    const j = menus.buscar(win, (i) => rJuego.test(norm(i.nombre)))
    if (!j) return false
    win = await menus.clic(bot, win, j.slot)
  }
  return false
}

async function porMenu (juego, modo) {
  const win = await menus.usarObjeto(bot, P.selector)
  if (!win) throw new Error('no hay selector de juegos en la mano')
  if (!(await elegirEnVentana(win, juego, modo))) { menus.cerrar(bot); throw new Error('el selector no tiene ese juego o modo') }
}

async function porNPC (juego, modo) {
  const npc = menus.buscarNPC(bot, JUEGOS[juego], 40)
  if (!npc) throw new Error('no veo el NPC del juego')
  const win = await menus.abrirNPC(bot, npc, irCerca)
  if (!win) return   // algunos NPC te meten directamente en cola
  if (!(await elegirEnVentana(win, juego, modo))) { menus.cerrar(bot); throw new Error('el menú del NPC no tiene ese modo') }
}

async function irCerca (pos, rango = 2) {
  const { goals } = require('mineflayer-pathfinder')
  try { await bot.pathfinder.goto(new goals.GoalNear(pos.x, pos.y, pos.z, rango)) } catch (e) {}
}

async function otraPartida () {
  estado.accion = 'buscando otra partida'
  const win = await menus.usarObjeto(bot, P.jugarOtra)
  if (win) {   // algunos servidores abren un menú al pulsar «jugar de nuevo»
    const ok = await elegirEnVentana(win, juegoAhora(), cfg.modalidad)
    if (!ok) menus.cerrar(bot)
  }
  if (await esperarFase((x) => x === 'espera' || x === 'partida', 10000)) return
  // si no, al lobby y desde ahí
  bot.chat(perfil.lobby)
  await esperarFase((x) => x === 'lobby', 8000)
  if (det.fase !== 'lobby') det.cambiar('lobby', 'forzado')
}

async function jugarPartida () {
  const juego = det.juego || juegoAhora()
  estado.accion = `jugando a ${juego}`
  let Cerebro = null
  try { Cerebro = require(juego === 'skywars' ? './skywars' : './bedwars') } catch (e) { Cerebro = null }
  if (!Cerebro) { await esperarFase((x) => x !== 'partida' && x !== 'muerto', 3600000); return }
  cerebro = new Cerebro({ bot, det, cfg, perfil, diario, estado, log, evento })
  try { await cerebro.jugar() } finally { cerebro.parar && cerebro.parar('fin'); cerebro = null }
}

async function salir (motivo) {
  estado.saliendo = true
  log(`Salgo: ${motivo}`)
  evento('detenido', { motivo })
  try { bot.quit() } catch (e) {}
  setTimeout(() => process.exit(0), 800)
}

// ------------------------------------------------------------- estado ---
function resumen () {
  const base = { ...estado, servidor: perfil.nombre, perfil: cfg.servidor, juego_elegido: juegoAhora(), modalidad: cfg.modalidad,
    estilo: cfg.estilo, estilo_partida: cfg.estilo_partida || null, chat: cfg.chat }
  if (!bot || !bot.entity) return base
  const p = bot.entity.position
  const cerca = Object.values(bot.players).filter((j) => j.entity && j.username !== bot.username)
    .map((j) => ({ nombre: j.username, distancia: Math.round(j.entity.position.distanceTo(p) * 10) / 10 }))
    .filter((j) => j.distancia < 40).sort((a, b) => a.distancia - b.distancia).slice(0, 8)
  return {
    ...base,
    usuario: bot.username,
    version: bot.version,
    salud: Math.round(bot.health || 0),
    comida: Math.round(bot.food || 0),
    posicion: [Math.round(p.x), Math.round(p.y), Math.round(p.z)],
    en_mano: bot.heldItem ? bot.heldItem.name : null,
    inventario: inventarioResumido(),
    cerca,
    partida: det ? det.resumen() : null,
    cerebro: cerebro && cerebro.resumen ? cerebro.resumen() : null
  }
}

function inventarioResumido () {
  const r = {}
  for (const i of bot.inventory.items()) r[i.name] = (r[i.name] || 0) + i.count
  return r
}

// ---------------------------------------------------------- puente HTTP ---
function leerCuerpo (req) {
  return new Promise((resolve, reject) => {
    let d = ''
    req.on('data', (c) => { d += c; if (d.length > 1e6) req.destroy() })
    req.on('end', () => { try { resolve(d ? JSON.parse(d) : {}) } catch (e) { reject(e) } })
    req.on('error', reject)
  })
}

const servidor = http.createServer(async (req, res) => {
  const ok = (obj, codigo = 200) => { res.writeHead(codigo, { 'Content-Type': 'application/json; charset=utf-8' }); res.end(JSON.stringify(obj)) }
  try {
    const u = new URL(req.url, 'http://127.0.0.1')
    const r = u.pathname
    if (req.method === 'GET' && r === '/salud') return ok({ ok: true, modo: 'jugador', conectado: estado.conectado })
    if (req.method === 'GET' && r === '/estado') return ok(resumen())
    if (req.method === 'GET' && r === '/eventos') return ok({ eventos: eventosDesde(Number(u.searchParams.get('desde') || 0)) })
    if (req.method === 'POST' && r === '/plan') {   // la IA propone un plan; el cerebro decide si lo sigue
      const b = await leerCuerpo(req)
      estado.plan = { ...b, t: Date.now() }
      if (cerebro && cerebro.alPlan) cerebro.alPlan(estado.plan)
      return ok({ ok: true })
    }
    if (req.method === 'POST' && r === '/decir') {
      const b = await leerCuerpo(req)
      if (bot && estado.conectado && b.texto) {
        const t = String(b.texto).replace(/[\r\n]+/g, ' ').slice(0, 100)
        if (b.todos && det && det.fase === 'partida' && cfg.modalidad !== 'solo') bot.chat('/shout ' + t)
        else bot.chat(t)
      }
      return ok({ ok: true })
    }
    if (req.method === 'POST' && r === '/ajustes') {
      const b = await leerCuerpo(req)
      for (const k of ['juego', 'modalidad', 'insane', 'estilo', 'estilo_partida', 'puente', 'chat', 'dueno', 'party', 'partidas']) if (k in b) cfg[k] = b[k]
      if (cfg.partidas && estado.partidasJugadas >= cfg.partidas) estado.pararTrasPartida = true
      // en plena partida: el estilo y el puente nuevos valen ya
      if (cerebro && cerebro.cambiarEstilo && ('estilo' in b || 'puente' in b)) {
        const e = cfg.estilo === 'adaptativo' ? (cfg.estilo_partida || 'equilibrado') : cfg.estilo
        if (e !== cerebro.estilo) cerebro.cambiarEstilo(e, 'cambiado desde PilotoPC')
        else if (cerebro.mov) cerebro.mov.modoPuente = cerebro.modoPuente(e)
      }
      log('Ajustes cambiados: ' + Object.keys(b).join(', '))
      return ok({ ok: true })
    }
    if (req.method === 'POST' && r === '/pausa') { const b = await leerCuerpo(req); estado.pausado = !!b.pausa; return ok({ ok: true }) }
    if (req.method === 'POST' && r === '/terminar') { estado.pararTrasPartida = true; return ok({ ok: true }) }
    if (req.method === 'POST' && r === '/salir') { ok({ ok: true }); return salir('me lo han pedido') }
    ok({ ok: false, mensaje: 'ruta desconocida' }, 404)
  } catch (e) {
    ok({ ok: false, mensaje: e.message }, 500)
  }
})
servidor.on('error', (e) => { log('No se pudo abrir el puente:', e.message); process.exit(2) })
// si PilotoPC se cierra de golpe (sin pedirme salir), no me quedo jugando solo
const padre = Number(process.env.PILOTO_PADRE || 0)
if (padre) {
  setInterval(() => {
    try { process.kill(padre, 0) } catch (e) { if (e.code === 'ESRCH' && !estado.saliendo) salir('PilotoPC se ha cerrado') }
  }, 5000).unref()
}
servidor.listen(Number(cfg.puerto_puente), '127.0.0.1', () => {
  log(`Puente del modo Jugador en http://127.0.0.1:${cfg.puerto_puente}`)
  conectar()
  ciclo()
})
process.on('unhandledRejection', (e) => log('Error interno:', e && e.message ? e.message : String(e)))
process.on('uncaughtException', (e) => log('Excepción:', e && e.message ? e.message : String(e)))
