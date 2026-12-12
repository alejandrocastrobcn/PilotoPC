'use strict'
// Necesita el campo de pruebas en marcha: pruebas/minecraft/montar.sh CARPETA 25580 en -Darena.min=2 -Darena.cuenta=5
// Pruebas de M2 en el servidor de pruebas real: puentes, pilar, salvarse del vacío, duelo contra muñeco y bot contra bot.
// Uso: node prueba_m2.js <puente|god|islas|godislas|pilar|clutch|duelo|bots|todo> [veces]
const path = require('path')
const BASE = path.join(__dirname, '..', '..', 'minecraft_bot')
const mineflayer = require(path.join(BASE, 'node_modules/mineflayer'))
const { pathfinder, Movements } = require(path.join(BASE, 'node_modules/mineflayer-pathfinder'))
const { Vec3 } = require(path.join(BASE, 'node_modules/vec3'))
const { Movimiento } = require(path.join(BASE, 'pro/movimiento'))
const { Combate } = require(path.join(BASE, 'pro/combate'))
const inv = require(path.join(BASE, 'pro/inventario'))
const rcon = require('./rcon')

const PUERTO = 25580
const esperar = (ms) => new Promise((r) => setTimeout(r, ms))
const azar = (a, b) => a + Math.random() * (b - a)
let R

function crear (nombre) {
  return new Promise((resolve, reject) => {
    const b = mineflayer.createBot({ host: '127.0.0.1', port: PUERTO, username: nombre, version: '1.8.9', auth: 'offline' })
    require(path.join(BASE, 'pro/mundo'))(b)
    b.loadPlugin(pathfinder)
    let ultimo = Date.now()
    b.on('physicsTick', () => { ultimo = Date.now() })
    const vig = setInterval(() => {
      if (!b.entity || Date.now() - ultimo < 2000) return
      const p = b.entity.position
      console.log(`DIAG ${nombre} física parada:`, JSON.stringify({ pos: p.toString(), col: !!b.world.getColumnAt(p), bloque: b.blockAt(p) && b.blockAt(p).name, vivo: b.isAlive, vida: b.health, modo: b.game.gameMode }))
      ultimo = Date.now()
    }, 1000)
    b.once('end', () => clearInterval(vig))
    b.once('spawn', () => {
      const m = new Movements(b)
      m.allowParkour = false; m.canDig = false; m.allow1by1towers = false; m.scafoldingBlocks = []
      b.pathfinder.setMovements(m)
      resolve(b)
    })
    b.once('kicked', (r) => reject(new Error('kick ' + r)))
    b.on('error', () => {})
  })
}

async function partida (bots, modo = 'solo_insane') {
  for (const b of bots) { b.chat('/lobby') }
  await esperar(1500)
  for (const b of bots) { b.chat('/play ' + modo); await esperar(400) }
  const t0 = Date.now()
  while (Date.now() - t0 < 40000) {
    if (bots.every((b) => b.game.gameMode === 'survival')) break
    await esperar(250)
  }
  if (!bots.every((b) => b.game.gameMode === 'survival')) throw new Error('la partida no empezó')
  await esperar(1500)   // aterrizar
  const d = await R('arena donde ' + bots[0].username)
  const m = d.match(/partida=(-?\d+),(\d+)/)
  return { ox: Number(m[1]), Y: Number(m[2]) }
}

async function vivo (nombre) {
  const d = await R('arena donde ' + nombre)
  const m = d.match(/ ([-\d.]+) ([-\d.]+) ([-\d.]+) vida=([\d.]+) modo=(\w+)/)
  return { y: Number(m[2]), vida: Number(m[4]), modo: m[5], txt: d }
}

// ----------------------------------------------------------------- puente ---
async function pruebaPuente (veces, modos = ['seguro', 'rapido']) {
  const yo = await crear('Piloto')
  const otro = await crear('Rival')
  const res = []
  for (let i = 0; i < veces; i++) {
    const g = await partida([yo, otro])
    const mov = new Movimiento(yo, { log: (...a) => console.log('  [mov]', ...a), puente: modos[i % modos.length] })
    await R(`give Piloto wool ${64} 14`)
    await esperar(600)
    const destino = new Vec3(g.ox + 0.5, g.Y + 1, 0.5)
    const p0 = yo.entity.position.clone()
    console.log(`Puente ${i + 1} (${mov.modoPuente}): de ${p0.floored()} al centro ${destino.floored()}, ${Math.round(p0.distanceTo(destino))} bloques`)
    const t0 = Date.now()
    const r = await mov.llegar(destino, { rango: 2 })
    const s = (Date.now() - t0) / 1000
    const v = await vivo('Piloto')
    const llegado = yo.entity.position.distanceTo(destino) < 4
    console.log(`  → ${JSON.stringify(r)} en ${s.toFixed(1)} s, a ${yo.entity.position.distanceTo(destino).toFixed(1)} del centro, vida ${v.vida}, modo ${v.modo}, stats ${JSON.stringify(mov.stats)}`)
    res.push({ ok: r.ok && llegado && v.modo === 'SURVIVAL', s, bloques: r.bloques })
    // y ahora en diagonal desde el centro, sobre el vacío
    if (r.ok) {
      const ang = azar(0.35, 1.2) * (i % 2 ? 1 : -1)
      const diag = new Vec3(g.ox + 0.5 + Math.sin(ang) * 16, g.Y + 1, 0.5 - Math.cos(ang) * 16)
      await mov.ir(new Vec3(g.ox + 0.5 + Math.sin(ang) * 3, g.Y + 1, 0.5 - Math.cos(ang) * 3), { rango: 0.8 })
      const t1 = Date.now()
      const r2 = await mov.puente(diag, { rango: 1.5 })
      const v2 = await vivo('Piloto')
      const ok2 = r2.ok && v2.modo === 'SURVIVAL' && Math.hypot(yo.entity.position.x - diag.x, yo.entity.position.z - diag.z) < 2.5
      console.log(`  diagonal ${(ang * 57.3).toFixed(0)}°: ${JSON.stringify(r2)} en ${((Date.now() - t1) / 1000).toFixed(1)} s, ${ok2 ? 'OK' : 'MAL'} (${v2.txt})`)
      res.push({ ok: ok2 })
    }
    mov.cerrar()
    yo.chat('/lobby'); otro.chat('/lobby')
    await esperar(1500)
  }
  yo.quit(); otro.quit()
  return res
}

// ----------------------------------------------------------------- pilar ---
async function pruebaPilar () {
  const yo = await crear('Piloto')
  const otro = await crear('Rival')
  await partida([yo, otro])
  const mov = new Movimiento(yo)
  await R('give Piloto wool 32 5')
  await esperar(500)
  const y0 = yo.entity.position.y
  const n = await mov.pilar(5)
  await esperar(500)
  const sub = yo.entity.position.y - y0
  console.log(`Pilar: subidos ${n}, altura ${sub.toFixed(2)}`)
  mov.cerrar()
  yo.quit(); otro.quit()
  return [{ ok: n === 5 && sub > 4.9 }]
}

// ----------------------------------------------------------------- clutch ---
async function pruebaClutch (veces) {
  const yo = await crear('Piloto')
  const otro = await crear('Rival')
  const res = []
  let g = await partida([yo, otro])
  const mov = new Movimiento(yo, { log: (...a) => console.log('  [mov]', ...a) })
  await R('give Piloto wool 64 14')
  for (let i = 0; i < veces; i++) {
    let v = await vivo('Piloto')
    if (v.modo !== 'SURVIVAL') { yo.chat('/lobby'); otro.chat('/lobby'); await esperar(2000); g = await partida([yo, otro]); await R('give Piloto wool 64 14') }
    // al borde del centro (piedra 9x9: de -4 a 4) mirando hacia dentro, y empujón hacia fuera
    const lado = [[3.7, 0, 1, 0], [-3.7, 0, -1, 0], [0, 3.7, 0, 1], [0, -3.7, 0, -1]][i % 4]
    await R(`arena centro Piloto ${lado[0]} ${lado[1]}`)
    await esperar(900)
    const fuerza = azar(0.55, 0.95)
    await R(`arena empujar Piloto ${(lado[2] * fuerza).toFixed(2)} ${azar(0.25, 0.42).toFixed(2)} ${(lado[3] * fuerza).toFixed(2)}`)
    await esperar(3500)
    v = await vivo('Piloto')
    const ok = v.modo === 'SURVIVAL' && v.y > g.Y - 3
    console.log(`Clutch ${i + 1}: empujón ${fuerza.toFixed(2)} → ${ok ? 'SALVADO' : 'CAÍDO'} (${v.txt})`)
    res.push({ ok })
  }
  console.log('  stats', JSON.stringify(mov.stats))
  mov.cerrar()
  yo.quit(); otro.quit()
  return res
}

// ----------------------------------------------------------------- islas (Bedwars) ---
async function pruebaIslas (veces, modos = ['seguro', 'rapido']) {
  const yo = await crear('Piloto')
  const otro = await crear('Rival')
  const res = []
  for (let i = 0; i < veces; i++) {
    await partida([yo, otro], 'bedwars_eight_one')
    const mov = new Movimiento(yo, { log: (...a) => console.log('  [mov]', ...a), puente: modos[i % modos.length] })
    await R('give Piloto wool 64 14')
    await esperar(1500)
    const ids = yo.registry.blocksArray.filter((x) => x.name === 'bed').map((x) => x.id)
    const camas = yo.findBlocks({ matching: ids, maxDistance: 128, count: 10 })
    const lejos = camas.sort((a, b) => b.distanceTo(yo.entity.position) - a.distanceTo(yo.entity.position))[0]
    if (!lejos) { console.log('sin cama enemiga'); break }
    const destino = lejos.offset(0.5, 0, 0.5)
    console.log(`Islas ${i + 1} (${mov.modoPuente}): de ${yo.entity.position.floored()} a la cama ${lejos}, ${yo.entity.position.distanceTo(destino).toFixed(0)} bloques`)
    const t0 = Date.now()
    const reloj = setInterval(() => console.log(`   t=${((Date.now() - t0) / 1000).toFixed(0)} pos ${yo.entity.position.floored()} suelo=${yo.entity.onGround} puenteando=${mov.puenteando} bloques=${mov.stats.bloques}`), 4000)
    const r = await mov.llegar(destino, { rango: 3 })
    clearInterval(reloj)
    const d = yo.entity.position.distanceTo(destino)
    const v = await vivo('Piloto')
    console.log(`  → ${JSON.stringify(r)} en ${((Date.now() - t0) / 1000).toFixed(1)} s, a ${d.toFixed(1)} de la cama, modo ${v.modo}, stats ${JSON.stringify(mov.stats)}`)
    res.push({ ok: r.ok && d < 5 && v.modo === 'SURVIVAL', s: (Date.now() - t0) / 1000 })
    mov.cerrar()
    yo.chat('/lobby'); otro.chat('/lobby')
    await esperar(2000)
  }
  yo.quit(); otro.quit()
  return res
}

// ----------------------------------------------------------------- muñeco ---
/** Rival de prueba: se mueve a lo loco, pega flojo (4–6 cps, puntería mala) y no evita el vacío a propósito. */
function munecoPeleon (b, objetivo, { cps = 5, punteria = 0.5 } = {}) {
  let parar = false
  let lado = 'left'
  ;(async () => {
    while (!parar) {
      const o = b.players[objetivo] && b.players[objetivo].entity
      if (o && b.entity) {
        const d = o.position.distanceTo(b.entity.position)
        await b.lookAt(o.position.offset(azar(-0.6, 0.6), 1.3 + azar(-0.4, 0.4), azar(-0.6, 0.6)), true)
        b.setControlState('forward', d > 2.5)
        b.setControlState('sprint', d > 2.5)
        if (Math.random() < 0.08) lado = lado === 'left' ? 'right' : 'left'
        b.setControlState(lado, true); b.setControlState(lado === 'left' ? 'right' : 'left', false)
        if (d < 3 && Math.random() < punteria) b.attack(o)
      }
      await esperar(1000 / cps)
    }
    for (const c of ['forward', 'sprint', 'left', 'right']) b.setControlState(c, false)
  })()
  return () => { parar = true }
}

async function pruebaDuelo (veces) {
  const yo = await crear('Piloto')
  const otro = await crear('Rival')
  const res = []
  for (let i = 0; i < veces; i++) {
    await partida([yo, otro])
    const mov = new Movimiento(yo)
    const com = new Combate(yo, { mov, cfg: { modalidad: 'solo' }, log: (...a) => console.log('  [com]', ...a) })
    com.estilo(['equilibrado', 'agresivo', 'defensivo'][i % 3])
    for (const n of ['Piloto', 'Rival']) {
      await R(`give ${n} iron_sword 1`); await R(`give ${n} iron_chestplate 1`); await R(`give ${n} wool 32 0`)
    }
    await R('give Piloto golden_apple 1')
    await R('arena centro Piloto -2.5 0'); await R('arena centro Rival 2.5 0')
    await esperar(800)
    await inv.ponerArmadura(yo); await inv.ponerArmadura(otro)
    await inv.empunar(otro, inv.mejorArma(otro))
    const pararMuneco = munecoPeleon(otro, 'Piloto', { cps: 5, punteria: 0.45 })
    const rival = otro.entity && yo.players.Rival.entity
    const t0 = Date.now()
    const r = rival ? await com.pelear(yo.players.Rival.entity, { maxMs: 60000, cancelar: () => yo.game.gameMode !== 'survival' }) : 'sin rival'
    pararMuneco()
    await esperar(1200)
    const vy = await vivo('Piloto'); const vr = await vivo('Rival')
    const gane = vy.modo === 'SURVIVAL' && vr.modo !== 'SURVIVAL'
    console.log(`Duelo ${i + 1} [${com.nombreEstilo}]: ${r} en ${((Date.now() - t0) / 1000).toFixed(1)} s → ${gane ? 'GANA PILOTO' : 'no gana'} | yo ${vy.vida} ${vy.modo} | rival ${vr.modo} | ${JSON.stringify(com.resumen())} clutch ${JSON.stringify(mov.stats)}`)
    res.push({ ok: gane, r, cps: com.stats.golpes / ((Date.now() - t0) / 1000) })
    com.cerrar(); mov.cerrar()
    yo.chat('/lobby'); otro.chat('/lobby')
    await esperar(2000)
  }
  yo.quit(); otro.quit()
  return res
}

// ----------------------------------------------------------------- bot contra bot ---
async function pruebaBots (veces) {
  const a = await crear('Piloto')
  const b = await crear('Rival')
  const res = []
  for (let i = 0; i < veces; i++) {
    await partida([a, b])
    const ma = new Movimiento(a); const mb = new Movimiento(b)
    const ca = new Combate(a, { mov: ma, cfg: { modalidad: 'solo' } }); const cb = new Combate(b, { mov: mb, cfg: { modalidad: 'solo' } })
    ca.estilo('agresivo'); cb.estilo(['equilibrado', 'defensivo', 'agresivo'][i % 3])
    for (const n of ['Piloto', 'Rival']) { await R(`give ${n} stone_sword 1`); await R(`give ${n} wool 32 0`) }
    await R('arena centro Piloto -3 0'); await R('arena centro Rival 3 0')
    await esperar(800)
    const t0 = Date.now()
    const fin = () => a.game.gameMode !== 'survival' || b.game.gameMode !== 'survival'
    const [ra, rb] = await Promise.all([
      ca.pelear(a.players.Rival.entity, { maxMs: 60000, cancelar: fin }),
      cb.pelear(b.players.Piloto.entity, { maxMs: 60000, cancelar: fin })
    ])
    await esperar(1200)
    const va = await vivo('Piloto'); const vb = await vivo('Rival')
    const caidos = [va, vb].filter((v) => v.modo !== 'SURVIVAL').length
    console.log(`Bots ${i + 1} [agresivo vs ${cb.nombreEstilo}]: ${ra}/${rb} en ${((Date.now() - t0) / 1000).toFixed(1)} s | Piloto ${va.modo} ${va.vida} golpes ${ca.stats.golpes} aciertos ${ca.stats.aciertos} | Rival ${vb.modo} ${vb.vida} golpes ${cb.stats.golpes} aciertos ${cb.stats.aciertos} | clutch ${ma.stats.clutches}/${mb.stats.clutches}`)
    res.push({ ok: caidos === 1, ganador: va.modo === 'SURVIVAL' ? 'Piloto' : 'Rival' })
    ca.cerrar(); cb.cerrar(); ma.cerrar(); mb.cerrar()
    a.chat('/lobby'); b.chat('/lobby')
    await esperar(2000)
  }
  a.quit(); b.quit()
  return res
}

;(async () => {
  R = await rcon(PUERTO + 10)
  const modo = process.argv[2] || 'todo'
  const veces = Number(process.argv[3] || 3)
  const tabla = {
    islas: pruebaIslas,
    god: (n) => pruebaPuente(n, ['god']),            // godbridge: puente recto y en L sobre el vacío
    godislas: (n) => pruebaIslas(n, ['god']),         // godbridge de isla a isla en Bedwars
    puente: pruebaPuente,
    pilar: pruebaPilar,
    clutch: pruebaClutch,
    duelo: pruebaDuelo,
    bots: pruebaBots
  }
  const todos = modo === 'todo' ? Object.keys(tabla).filter((m) => !/islas|god/.test(m)) : [modo]
  const resumen = {}
  for (const m of todos) {
    try {
      const r = await tabla[m](veces)
      resumen[m] = `${r.filter((x) => x.ok).length}/${r.length}`
    } catch (e) { resumen[m] = 'ERROR ' + e.message; console.log(e.stack) }
    await esperar(1500)
  }
  console.log('RESUMEN', JSON.stringify(resumen))
  R.cerrar()
  process.exit(0)
})()
