'use strict'
// Versiones 1.9+ (guardado, sin optimizar de momento: el foco es 1.8.8).
// Necesita un Paper 1.20.4 con server-port=25582, enable-rcon=true, rcon.port=25592, rcon.password=pruebas, online-mode=false, mundo plano.
// Combate 1.9+ (enfriamiento del ataque) en Paper 1.20.4: Piloto (Combate) contra muñeco en suelo plano.
const path = require('path')
const BASE = path.join(__dirname, '..', '..', 'minecraft_bot')
const mineflayer = require(path.join(BASE, 'node_modules/mineflayer'))
const { pathfinder, Movements } = require(path.join(BASE, 'node_modules/mineflayer-pathfinder'))
const { Movimiento } = require(path.join(BASE, 'pro/movimiento'))
const { Combate } = require(path.join(BASE, 'pro/combate'))
const inv = require(path.join(BASE, 'pro/inventario'))
const rcon = require('./rcon')
const esperar = (ms) => new Promise((r) => setTimeout(r, ms))
function crear (n) {
  return new Promise((res, rej) => {
    const b = mineflayer.createBot({ host: '127.0.0.1', port: 25582, username: n, version: '1.20.4', auth: 'offline' })
    b.loadPlugin(pathfinder)
    b.once('spawn', () => { b.pathfinder.setMovements(new Movements(b)); res(b) })
    b.once('kicked', (r) => rej(new Error(JSON.stringify(r))))
    b.on('error', (e) => console.log('error', n, e.message))
  })
}
;(async () => {
  const R = await rcon(25592)
  const yo = await crear('Piloto'); const otro = await crear('Rival')
  await esperar(1000)
  console.log('versión', yo.version, '1.9+:', yo.registry.version['>=']('1.9'))
  const res = []
  for (let i = 0; i < 3; i++) {
    await R('gamemode survival Piloto'); await R('gamemode survival Rival')
    await R('effect clear Piloto'); await R('effect clear Rival')
    await R('clear Piloto'); await R('clear Rival')
    await R('give Piloto iron_sword'); await R('give Rival wooden_sword')
    await R('tp Piloto 0 -60 0'); await R('tp Rival 4 -60 0')
    await esperar(1500)
    const mov = new Movimiento(yo); const com = new Combate(yo, { mov, cfg: { modalidad: 'solo' } })
    com.estilo('agresivo')
    // muñeco: se mueve de lado y pega de vez en cuando
    let parar = false
    ;(async () => { let l = 'left'; while (!parar) { const o = otro.players.Piloto && otro.players.Piloto.entity; if (o) { await otro.lookAt(o.position.offset(0, 1.4, 0), true); otro.setControlState(l, true); if (Math.random() < 0.1) { otro.setControlState(l, false); l = l === 'left' ? 'right' : 'left' } if (o.position.distanceTo(otro.entity.position) < 3 && Math.random() < 0.3) otro.attack(o) } await esperar(250) } })()
    const golpes = []
    const orig = yo.attack.bind(yo)
    yo.attack = (t, s) => { golpes.push(Date.now()); return orig(t, s) }
    const t0 = Date.now()
    const r = await com.pelear(yo.players.Rival.entity, { maxMs: 40000 })
    parar = true
    const gaps = golpes.slice(1).map((t, k) => t - golpes[k])
    const minGap = gaps.length ? Math.min(...gaps) : 0
    console.log(`v1.20 duelo ${i + 1}: ${r} en ${((Date.now() - t0) / 1000).toFixed(1)} s, golpes ${golpes.length}, aciertos ${com.stats.aciertos}, separación mínima ${minGap} ms (espada: 625 ms), vida ${yo.health.toFixed(1)}`)
    res.push(r === 'muerto' || r === 'desaparecido')
    yo.attack = orig
    com.cerrar(); mov.cerrar()
    await esperar(4000)   // el muñeco reaparece
    otro.respawn && otro.isAlive === false && otro.respawn()
    await esperar(2000)
  }
  console.log('RESUMEN v1.20', res.filter(Boolean).length + '/' + res.length)
  yo.quit(); otro.quit(); R.cerrar(); process.exit(0)
})()
