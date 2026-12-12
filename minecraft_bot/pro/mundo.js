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
