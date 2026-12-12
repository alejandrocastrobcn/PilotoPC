'use strict'
// Partida completa entre dos bots del modo Jugador (cada uno con su estilo), sin nadie que les diga nada.
// Necesita el campo de pruebas en marcha (montar.sh ... en -Darena.min=2 -Darena.cuenta=5).
// Uso: node prueba_juego.js <bedwars|skywars> <estiloPiloto> <estiloRival|muneco> [minutos] [puerto]
// Con «muneco» el rival es un bot quieto con la cama tapada con lana (para probar la cadena completa:
// puente, romper defensa y cama, muerte final y victoria).
const { spawn } = require('child_process')
const path = require('path')
const os = require('os')

const [juego = 'bedwars', e1 = 'agresivo', e2 = 'defensivo', minutos = '10', puerto = '25580'] = process.argv.slice(2)
const JUGADOR = path.join(__dirname, '..', '..', 'minecraft_bot', 'pro', 'jugador.js')
const datos = process.env.DATOS || path.join(os.tmpdir(), 'pilotopc_prueba_juego')
const esperar = (ms) => new Promise((r) => setTimeout(r, ms))
const INTERESA = new Set(['tarea', 'compra', 'mejora', 'cama_tapada', 'ataque', 'cama', 'muerte', 'resultado', 'pelea', 'partida_empieza',
  'partida_fin', 'mapa', 'estilo', 'cama_rota_por_mi', 'expulsado', 'detenido', 'equipo', 'saqueo', 'cofre'])

/** Rival quieto: entra en la partida, se le tapa la cama con lana (por RCON) y no hace nada más. */
async function muneco (nombre) {
  const BASE = path.join(__dirname, '..', '..', 'minecraft_bot')
  const mineflayer = require(path.join(BASE, 'node_modules/mineflayer'))
  const mundo = require(path.join(BASE, 'pro/mundo'))
  const { Vec3 } = require(path.join(BASE, 'node_modules/vec3'))
  const R = await require('./rcon')(Number(puerto) + 10)
  const b = mineflayer.createBot({ host: '127.0.0.1', port: Number(puerto), username: nombre, version: '1.8.9', auth: 'offline' })
  mundo(b)
  b.on('error', () => {})
  await new Promise((resolve) => b.once('spawn', resolve))
  await esperar(1500)
  b.chat('/play ' + (juego === 'skywars' ? 'solo_insane' : 'bedwars_eight_one'))
  const j = { nombre, puente: 0, h: { kill: () => b.quit() }, ultimo: 0, fin: null, muneco: true, bot: b }
  ;(async () => {
    while (!b.game || b.game.gameMode !== 'survival') await esperar(250)
    await esperar(2500)
    const ids = b.registry.blocksArray.filter((x) => x.name === 'bed').map((x) => x.id)
    const yc = Math.floor(b.entity.position.y)
    const camas = (await mundo.escanear(b, { ids, centro: b.entity.position, radio: 12, y0: yc - 4, y1: yc + 4 }))
    if (!camas.length) { console.log('muñeco: no encuentro mi cama'); return }
    const libre = (p) => { const x = b.blockAt(p); return !x || x.boundingBox === 'empty' }
    const celdas = new Map()
    for (const c of camas) {
      for (const d of [[0, 1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1]]) {
        const n = c.offset(...d)
        if (camas.some((q) => q.equals(n)) || !libre(n)) continue
        if (d[1] === 0) { const suelo = b.blockAt(n.offset(0, -1, 0)); if (!suelo || suelo.boundingBox !== 'block') continue }
        celdas.set(n.toString(), n)
      }
    }
    for (const n of celdas.values()) await R(`arena bloque ${nombre} ${n.x} ${n.y} ${n.z} WOOL 11`)
    console.log(`muñeco: cama en ${camas[0]} tapada con ${celdas.size} bloques de lana`)
    j.cama = camas
  })().catch((e) => console.log('muñeco:', e.message))
  b.on('messagestr', (m) => { if (/bed|cama|VICTORY|GAME OVER|FINAL/i.test(m)) j.ultimoMensaje = m })
  return j
}

function arrancar (nombre, estilo, puente) {
  const cfg = { servidor: 'propio', host: '127.0.0.1', puerto: Number(puerto), version: '1.8.9', usuario: nombre, juego, modalidad: 'solo', estilo,
    puerto_puente: puente, partidas: 1, carpeta_datos: path.join(datos, nombre) }
  const h = spawn('node', [JUGADOR], { env: { PILOTO_DEPURAR: 'diag', ...process.env, PILOTO_BOT_CONFIG: JSON.stringify(cfg) } })
  h.stdout.on('data', (d) => { if (process.env.VER) process.stdout.write(`[${nombre}] ` + d) })
  h.stderr.on('data', (d) => { if (!/Deprecation|trace-deprecation|^\s+at /.test(String(d))) process.stdout.write(`[${nombre} ERR] ` + d) })
  return { nombre, puente, h, ultimo: 0, fin: null }
}

async function leer (j, t0) {
  if (j.muneco) return
  try {
    const r = await fetch(`http://127.0.0.1:${j.puente}/eventos?desde=${j.ultimo}`)
    const { eventos } = await r.json()
    for (const e of eventos) {
      j.ultimo = e.id
      if (e.tipo === 'partida_fin') j.fin = e
      const ver = INTERESA.has(e.tipo) || (e.tipo === 'log' && /Cama|cama|Compras|Mejora|Pelea|Voy a|No |Bola|salvado|perla|Mapa|Fallo|tapada|DIAG|godbridge/.test(e.texto))
      if (!ver) continue
      const s = ((Date.now() - t0) / 1000).toFixed(0).padStart(4)
      const cuerpo = e.tipo === 'log' ? e.texto : JSON.stringify({ ...e, id: undefined, t: undefined, tipo: undefined })
      console.log(`${s}s ${j.nombre.padEnd(6)} ${String(e.tipo).padEnd(14)} ${cuerpo.slice(0, 190)}`)
    }
  } catch (e) {}
}

;(async () => {
  const t0 = Date.now()
  const a = arrancar('Piloto', e1, 3102)
  await esperar(2500)
  const b = e2 === 'muneco' ? await muneco('Rival') : arrancar('Rival', e2, 3103)
  const limite = t0 + Number(minutos) * 60000
  let foto = Date.now() + 30000
  while (Date.now() < limite && !(a.fin && (b.fin || b.muneco))) {
    await leer(a, t0); await leer(b, t0)
    if (Date.now() > foto) {   // cada 30 s: dónde está cada uno y qué lleva
      foto = Date.now() + 30000
      for (const j of [a, b]) {
        if (j.muneco) continue
        try {
          const e = await (await fetch(`http://127.0.0.1:${j.puente}/estado`)).json()
          const s = ((Date.now() - t0) / 1000).toFixed(0).padStart(4)
          console.log(`${s}s ${j.nombre.padEnd(6)} foto           pos ${JSON.stringify(e.posicion)} vida ${e.salud} mano ${e.en_mano} tarea ${e.cerebro && e.cerebro.tarea} inv ${JSON.stringify(e.inventario).slice(0, 150)}`)
        } catch (err) {}
      }
    }
    await esperar(700)
  }
  const resumen = {}
  for (const j of [a, b]) {
    if (j.muneco) { resumen[j.nombre] = {}; continue }
    try { resumen[j.nombre] = (await (await fetch(`http://127.0.0.1:${j.puente}/estado`)).json()) } catch (e) { resumen[j.nombre] = {} }
  }
  for (const j of [a, b]) {
    if (j.muneco) { console.log(`FIN ${j.nombre} [muñeco]: cama ${j.cama ? (j.bot.blockAt(j.cama[0]) && j.bot.blockAt(j.cama[0]).name) : '¿?'}, último aviso: ${j.ultimoMensaje || '-'}`); continue }
    const r = j.fin || {}
    const est = resumen[j.nombre]
    console.log(`FIN ${j.nombre} [${j === a ? e1 : e2}]: ${r.resultado || 'sin terminar'} ${JSON.stringify(r.stats || (est.partida && est.partida.stats) || {})} cerebro=${JSON.stringify(est.cerebro ? { tarea: est.cerebro.tarea, combate: est.cerebro.combate, mov: est.cerebro.movimiento, camas_rotas: est.cerebro.camas_rotas, tapada: est.cerebro.cama_tapada } : null)}`)
  }
  for (const j of [a, b]) { if (!j.muneco) try { await fetch(`http://127.0.0.1:${j.puente}/salir`, { method: 'POST' }) } catch (e) {} }
  await esperar(1500)
  for (const j of [a, b]) try { j.h.kill() } catch (e) {}
  process.exit(0)
})()
