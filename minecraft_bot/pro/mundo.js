'use strict'
/*
 * Arreglos del mundo para que el bot se comporte como el juego de verdad en mapas con vacío:
 *  1) El vacío entre islas son chunks sin ningún bloque; el servidor los manda «sin secciones» y mineflayer los
 *     trata como no cargados: la física del bot se congela al pisar uno (al hacer un puente, al caer...).
 *     El juego los trata como aire: aquí se crea un chunk vacío cuando el bot está en uno de ellos o al lado.
 *     Solo para los que el servidor ha dicho que están vacíos (no para los que aún no han llegado).
 *  2) En 1.8 los servidores cambian de mapa con un «respawn» de la misma dimensión; el juego borra entonces
 *     todos los chunks, pero mineflayer no, y quedarían restos del lobby: se borran igual que el juego.
 */
module.exports = function arreglarMundo (bot) {
  let Chunk = null
  const vacios = new Set()
  const clave = (x, z) => x + ',' + z

  bot._client.on('map_chunk', (p) => {
    if (p.bitMap === undefined) return
    if (p.groundUp && !p.bitMap) vacios.add(clave(p.x, p.z))
    else vacios.delete(clave(p.x, p.z))
  })
  bot._client.on('map_chunk_bulk', (p) => {
    for (const m of p.meta || []) {
      if (!m.bitMap) vacios.add(clave(m.x, m.z))
      else vacios.delete(clave(m.x, m.z))
    }
  })
  bot._client.on('respawn', () => {
    vacios.clear()
    try {
      if (bot.registry && !bot.registry.version['>=']('1.16')) {
        for (const k of Object.keys(bot.world.async.columns)) {
          const [x, z] = k.split(',').map(Number)
          bot.world.unloadColumn(x, z)
        }
      }
    } catch (e) {}
  })

  const vigilar = setInterval(() => {
    if (!bot.entity || !bot.entity.position || !bot.registry || !bot.game || !Number.isFinite(bot.entity.position.x)) return
    const cx = Math.floor(bot.entity.position.x / 16)
    const cz = Math.floor(bot.entity.position.z / 16)
    for (let dx = -2; dx <= 2; dx++) {
      for (let dz = -2; dz <= 2; dz++) {
        const x = cx + dx; const z = cz + dz
        if (!vacios.has(clave(x, z)) || bot.world.getColumn(x, z)) continue
        Chunk = Chunk || require('prismarine-chunk')(bot.registry)
        try { bot.world.setColumn(x, z, new Chunk({ minY: bot.game.minY, worldHeight: bot.game.height })) } catch (e) {}
      }
    }
  }, 150)
  bot.once('end', () => clearInterval(vigilar))
}

/**
 * Busca bloques (por id) en los trozos ya cargados, solo entre las alturas y0..y1 y a menos de `radio` en horizontal
 * de `centro`. En 1.8 bot.findBlocks mira uno a uno todos los bloques de cada sección y en un mapa grande deja
 * el bot congelado varios segundos (sin física: no se puede salvar si le empujan). Esto mira solo la franja de
 * alturas que interesa y cede el turno cada pocos trozos para que la física siga a 20 ticks por segundo.
 */
async function escanear (bot, { ids, centro, radio = 96, y0 = 0, y1 = 255, max = 100 }) {
  const { Vec3 } = require('vec3')
  const quiero = new Set(ids)
  const out = []
  if (!quiero.size) return out
  const cols = bot.world.async.columns
  const p = new Vec3(0, 0, 0)
  let n = 0
  for (const k of Object.keys(cols)) {
    const [cx, cz] = k.split(',').map(Number)
    const x0 = cx * 16; const z0 = cz * 16
    if (Math.abs(x0 + 8 - centro.x) > radio + 8 || Math.abs(z0 + 8 - centro.z) > radio + 8) continue
    const col = cols[k]
    if (!col) continue
    for (let y = Math.max(0, y0); y <= Math.min(255, y1); y++) {
      for (let x = 0; x < 16; x++) {
        for (let z = 0; z < 16; z++) {
          p.set(x, y, z)
          if (quiero.has(col.getBlockType(p))) {
            out.push(new Vec3(x0 + x, y, z0 + z))
            if (out.length >= max) return out
          }
        }
      }
    }
    if (++n % 4 === 0) await new Promise((resolve) => setImmediate(resolve))
  }
  return out
}

module.exports.escanear = escanear
