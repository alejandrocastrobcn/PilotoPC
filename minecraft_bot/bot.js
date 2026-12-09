'use strict'
/*
 * Bot de Minecraft de PilotoPC.
 * Entra en tu mundo como un jugador más y ejecuta acciones de alto nivel
 * (ir a, recolectar, craftear, atacar...). La IA local (Python) decide qué
 * acción hacer y se comunica con este proceso por HTTP en 127.0.0.1.
 *
 * Configuración: variable de entorno PILOTO_BOT_CONFIG (JSON).
 */
const http = require('http')
const path = require('path')
const mineflayer = require('mineflayer')
const { pathfinder, Movements, goals } = require('mineflayer-pathfinder')
const collectBlock = require('mineflayer-collectblock').plugin
const pvp = require('mineflayer-pvp').plugin
const { Vec3 } = require('vec3')

const cfg = Object.assign({
  host: 'localhost',
  puerto: 25565,
  usuario: 'PilotoBot',
  auth: 'offline',
  version: 'auto',
  puerto_puente: 3001,
  dueno: '',
  prefijo: 'bot',
  reconectar: true
}, JSON.parse(process.env.PILOTO_BOT_CONFIG || '{}'))

let bot = null
let mcData = null
let conectado = false
let saliendo = false
let ultimoError = ''
let mensajes = []
let cancelacionPendiente = false
let accionActual = null
let siguiendo = null
let intentos = 0

const log = (...a) => console.log('[bot]', ...a)
process.on('unhandledRejection', (e) => log('Error interno:', e && e.message ? e.message : e))
process.on('uncaughtException', (e) => log('Excepción:', e && e.message ? e.message : e))

// ---------------------------------------------------------------- alias ---
const ALIAS_BLOQUES = {
  madera: '_log', tronco: '_log', troncos: '_log', log: '_log', logs: '_log', arbol: '_log', 'árbol': '_log',
  piedra: 'stone', roca: 'stone', adoquin: 'cobblestone', 'adoquín': 'cobblestone', tierra: 'dirt',
  arena: 'sand', grava: 'gravel', hojas: '_leaves', arcilla: 'clay', nieve: 'snow_block', hielo: 'ice',
  carbon: 'coal_ore', 'carbón': 'coal_ore', hierro: 'iron_ore', oro: 'gold_ore', cobre: 'copper_ore',
  diamante: 'diamond_ore', diamantes: 'diamond_ore', redstone: 'redstone_ore', lapis: 'lapis_ore',
  esmeralda: 'emerald_ore', obsidiana: 'obsidian', cesped: 'grass_block', 'césped': 'grass_block',
  'mesa de trabajo': 'crafting_table', mesa: 'crafting_table', horno: 'furnace', cofre: 'chest', cama: '_bed',
  lana: '_wool', trigo: 'wheat', calabaza: 'pumpkin', sandia: 'melon', 'sandía': 'melon', 'caña': 'sugar_cane',
  cana: 'sugar_cane', cuarzo: 'nether_quartz_ore', ore: '_ore', menas: '_ore', minerales: '_ore'
}
const ALIAS_ITEMS = {
  palo: 'stick', palos: 'stick', tablones: '_planks', tablas: '_planks', planks: '_planks',
  'mesa de trabajo': 'crafting_table', antorcha: 'torch', antorchas: 'torch', horno: 'furnace', cofre: 'chest',
  'pico de madera': 'wooden_pickaxe', 'pico de piedra': 'stone_pickaxe', 'pico de hierro': 'iron_pickaxe',
  'pico de diamante': 'diamond_pickaxe', 'espada de madera': 'wooden_sword', 'espada de piedra': 'stone_sword',
  'espada de hierro': 'iron_sword', 'hacha de madera': 'wooden_axe', 'hacha de piedra': 'stone_axe',
  'pala de madera': 'wooden_shovel', 'pala de piedra': 'stone_shovel', lingote: 'iron_ingot',
  'lingote de hierro': 'iron_ingot', 'hierro crudo': 'raw_iron', carbon: 'coal', 'carbón': 'coal',
  pan: 'bread', cama: '_bed', madera: '_log', tronco: '_log', troncos: '_log', adoquin: 'cobblestone',
  'adoquín': 'cobblestone', piedra: 'cobblestone', tierra: 'dirt', escalera: 'ladder', puerta: 'oak_door',
  barco: 'oak_boat', cubo: 'bucket', escudo: 'shield'
}
const ALIAS_ENTIDADES = {
  vaca: 'cow', vacas: 'cow', cerdo: 'pig', cerdos: 'pig', oveja: 'sheep', ovejas: 'sheep', gallina: 'chicken',
  pollo: 'chicken', zombi: 'zombie', zombie: 'zombie', esqueleto: 'skeleton', 'araña': 'spider', arana: 'spider',
  creeper: 'creeper', enderman: 'enderman', bruja: 'witch', slime: 'slime', conejo: 'rabbit', caballo: 'horse',
  lobo: 'wolf', ahogado: 'drowned', aldeano: 'villager'
}
const NO_ROMPER = ['chest', 'trapped_chest', 'barrel', 'crafting_table', 'furnace', 'blast_furnace', 'smoker',
  'enchanting_table', 'anvil', 'bookshelf', 'glass', 'glass_pane', 'torch', 'wall_torch', 'lantern']

const norm = (s) => String(s || '').trim().toLowerCase().replace(/^minecraft:/, '')
const conGuiones = (s) => norm(s).replace(/\s+/g, '_')

function idsBloques (nombre) {
  let n = norm(nombre)
  n = ALIAS_BLOQUES[n] || conGuiones(n)
  const ids = new Set()
  const exacto = mcData.blocksByName[n]
  if (exacto) {
    ids.add(exacto.id)
    if (n.endsWith('_ore') && mcData.blocksByName['deepslate_' + n]) ids.add(mcData.blocksByName['deepslate_' + n].id)
  } else {
    const parte = n.replace(/^_+|_+$/g, '')
    for (const b of mcData.blocksArray) {
      const ok = n.startsWith('_') ? b.name.endsWith(n) : (n.endsWith('_') ? b.name.startsWith(n) : b.name.includes(parte))
      if (ok && !b.name.startsWith('potted_') && !b.name.includes('wall_') && !b.name.startsWith('stripped_')) ids.add(b.id)
    }
  }
  return [...ids]
}

function candidatosItem (nombre) {
  let n = norm(nombre)
  n = ALIAS_ITEMS[n] || conGuiones(n)
  if (mcData.itemsByName[n]) return [mcData.itemsByName[n]]
  const parte = n.replace(/^_+|_+$/g, '')
  return mcData.itemsArray.filter(i => n.startsWith('_') ? i.name.endsWith(n) : i.name.includes(parte))
}

function itemInventario (nombre) {
  const items = bot.inventory.items()
  let n = norm(nombre)
  n = ALIAS_ITEMS[n] || conGuiones(n)
  return items.find(i => i.name === n) ||
    items.find(i => n.startsWith('_') ? i.name.endsWith(n) : i.name.includes(n.replace(/^_+|_+$/g, '')))
}

function inventario () {
  const inv = {}
  for (const it of bot.inventory.items()) inv[it.name] = (inv[it.name] || 0) + it.count
  return inv
}

function diferencia (antes, despues) {
  const cambios = []
  for (const [k, v] of Object.entries(despues)) {
    const d = v - (antes[k] || 0)
    if (d > 0) cambios.push(`+${d} ${k}`)
  }
  for (const [k, v] of Object.entries(antes)) {
    const d = (despues[k] || 0) - v
    if (d < 0) cambios.push(`${d} ${k}`)
  }
  return cambios.length ? cambios.join(', ') : 'sin cambios en el inventario'
}

const r1 = (v) => Math.round(v * 10) / 10
const posTxt = (p) => `${Math.floor(p.x)} ${Math.floor(p.y)} ${Math.floor(p.z)}`
const esperar = (ms) => new Promise(resolve => setTimeout(resolve, ms))

function buscarJugador (nombre) {
  const n = norm(nombre)
  if (!n && cfg.dueno) return buscarJugador(cfg.dueno)
  const lista = Object.values(bot.players).filter(p => p.username !== bot.username)
  const pl = lista.find(p => p.username.toLowerCase() === n) || lista.find(p => p.username.toLowerCase().includes(n))
  if (!pl) throw new Error(`no hay ningún jugador llamado "${nombre}" en el servidor`)
  if (!pl.entity) throw new Error(`${pl.username} está demasiado lejos para verlo (más de ~100 bloques)`)
  return pl
}

// ------------------------------------------------------- cancelación ---
function detenerMovimiento () {
  siguiendo = null
  try { bot.pathfinder.stop() } catch (e) {}
  try { bot.pathfinder.setGoal(null) } catch (e) {}
  try { bot.pvp.stop() } catch (e) {}
  try { bot.collectBlock.cancelTask() } catch (e) {}
  try { bot.stopDigging() } catch (e) {}
  try { bot.clearControlStates() } catch (e) {}
}

function cancelarTodo (motivo) {
  detenerMovimiento()
  if (accionActual) accionActual.cancelar(motivo || 'cancelado')
}

function conCancelacion (nombre, fn, ms) {
  return new Promise((resolve, reject) => {
    let terminado = false
    let t = null
    const fin = (err, val) => {
      if (terminado) return
      terminado = true
      clearTimeout(t)
      accionActual = null
      if (err) reject(err); else resolve(val)
    }
    t = setTimeout(() => { detenerMovimiento(); fin(new Error(`tiempo agotado (${Math.round(ms / 1000)} s)`)) }, ms)
    accionActual = { nombre, cancelar: (m) => fin(new Error(m)) }
    Promise.resolve().then(fn).then(v => fin(null, v), e => fin(e))
  })
}

// ----------------------------------------------------------- helpers ---
async function irCerca (pos, rango = 2) {
  await bot.pathfinder.goto(new goals.GoalNear(pos.x, pos.y, pos.z, rango))
}

async function asegurarBloqueCerca (nombreBloque, nombreItem) {
  const id = mcData.blocksByName[nombreBloque].id
  let b = bot.findBlock({ matching: id, maxDistance: 32 })
  if (b) return b
  const it = itemInventario(nombreItem || nombreBloque)
  if (!it) return null
  const pos = await colocarCerca(it)
  return bot.blockAt(pos)
}

const SOLIDO = (b) => b && b.boundingBox === 'block' && !['water', 'lava'].includes(b.name)
const LIBRE = (b) => b && (b.boundingBox === 'empty' || ['water', 'short_grass', 'grass', 'tall_grass', 'snow'].includes(b.name)) &&
  !['lava'].includes(b.name)

async function colocarEn (pos, item) {
  pos = new Vec3(Math.floor(pos.x), Math.floor(pos.y), Math.floor(pos.z))
  const actual = bot.blockAt(pos)
  if (actual && !LIBRE(actual)) throw new Error(`ya hay un bloque (${actual.name}) en ${posTxt(pos)}`)
  const caras = [new Vec3(0, -1, 0), new Vec3(0, 1, 0), new Vec3(1, 0, 0), new Vec3(-1, 0, 0), new Vec3(0, 0, 1), new Vec3(0, 0, -1)]
  let ref = null
  let cara = null
  for (const c of caras) {
    const b = bot.blockAt(pos.plus(c))
    if (SOLIDO(b)) { ref = b; cara = c.scaled(-1); break }
  }
  if (!ref) throw new Error(`no hay ningún bloque sólido al lado de ${posTxt(pos)} donde apoyar el bloque`)
  if (bot.entity.position.distanceTo(pos.offset(0.5, 0.5, 0.5)) > 4) {
    await bot.pathfinder.goto(new goals.GoalNear(pos.x, pos.y, pos.z, 3))
  }
  // no colocar encima de nosotros mismos
  const pies = bot.entity.position.floored()
  if (pies.equals(pos) || pies.offset(0, 1, 0).equals(pos)) {
    await bot.pathfinder.goto(new goals.GoalInvert(new goals.GoalNear(pos.x, pos.y, pos.z, 1.5)))
  }
  await bot.equip(item, 'hand')
  try {
    await bot.placeBlock(ref, cara)
  } catch (e) {
    await esperar(300)
    const b = bot.blockAt(pos)
    if (!b || LIBRE(b)) throw e
  }
  return pos
}

async function colocarCerca (item) {
  const base = bot.entity.position.floored()
  const desplazamientos = []
  for (let r = 1; r <= 3; r++) {
    for (let dx = -r; dx <= r; dx++) {
      for (let dz = -r; dz <= r; dz++) {
        if (Math.max(Math.abs(dx), Math.abs(dz)) !== r) continue
        for (const dy of [0, 1, -1]) desplazamientos.push(new Vec3(dx, dy, dz))
      }
    }
  }
  for (const d of desplazamientos) {
    const p = base.plus(d)
    const b = bot.blockAt(p)
    const debajo = bot.blockAt(p.offset(0, -1, 0))
    if (LIBRE(b) && SOLIDO(debajo)) {
      try { return await colocarEn(p, item) } catch (e) { /* probar otra posición */ }
    }
  }
  throw new Error('no encontré sitio para colocar el bloque cerca')
}

const MADERAS = /^(oak|spruce|birch|jungle|acacia|dark_oak|mangrove|cherry|pale_oak|bamboo|crimson|warped)_(planks|log|wood|slab)$/
function describirReceta (receta) {
  const partes = []
  for (const d of receta.delta) {
    if (d.count >= 0) continue
    let nombre = mcData.items[d.id] ? mcData.items[d.id].name : String(d.id)
    const m = nombre.match(MADERAS)
    if (m) nombre = `${m[2] === 'planks' ? 'tablones' : m[2]} de cualquier madera (oak_${m[2]}, birch_${m[2]}...)`
    partes.push(`${-d.count}x ${nombre}`)
  }
  return partes.join(', ')
}

function mejorArma () {
  const orden = ['netherite_sword', 'diamond_sword', 'iron_sword', 'stone_sword', 'golden_sword', 'wooden_sword',
    'netherite_axe', 'diamond_axe', 'iron_axe', 'stone_axe', 'wooden_axe']
  for (const n of orden) {
    const it = bot.inventory.items().find(i => i.name === n)
    if (it) return it
  }
  return null
}

// ---------------------------------------------------------- acciones ---
const ACCIONES = {
  async decir ({ texto }) {
    if (!texto) throw new Error('falta "texto"')
    bot.chat(String(texto).slice(0, 250))
    return 'mensaje enviado'
  },

  async ir_a ({ x, y, z }) {
    if (x === undefined || z === undefined) throw new Error('faltan coordenadas x, z')
    if (y === undefined || y === null || y === '') await bot.pathfinder.goto(new goals.GoalNearXZ(Number(x), Number(z), 1))
    else await irCerca(new Vec3(Number(x), Number(y), Number(z)), 1)
    return `he llegado a ${posTxt(bot.entity.position)}`
  },

  async ir_a_jugador ({ jugador }) {
    const pl = buscarJugador(jugador)
    await irCerca(pl.entity.position, 2)
    return `estoy junto a ${pl.username}`
  },

  async seguir ({ jugador }) {
    const pl = buscarJugador(jugador)
    siguiendo = pl.username
    bot.pathfinder.setGoal(new goals.GoalFollow(pl.entity, 2), true)
    return `siguiendo a ${pl.username} (continúa hasta que digas "parar")`
  },

  async parar () {
    detenerMovimiento()
    return 'parado'
  },

  async recolectar ({ bloque, cantidad }) {
    const ids = idsBloques(bloque)
    if (!ids.length) throw new Error(`no conozco el bloque "${bloque}"`)
    const info = mcData.blocks[ids[0]]
    if (info.harvestTools) {
      const tiene = bot.inventory.items().some(i => info.harvestTools[i.type])
      if (!tiene) {
        const herr = Object.keys(info.harvestTools).map(id => mcData.items[id].name)
        throw new Error(`para conseguir ${info.name} necesito una de estas herramientas: ${herr.slice(0, 4).join(', ')}`)
      }
    }
    const objetivo = Math.max(1, Math.min(Number(cantidad) || 1, 128))
    const antes = inventario()
    let hechos = 0
    let sinEncontrar = 0
    while (hechos < objetivo) {
      const posiciones = bot.findBlocks({ matching: ids, maxDistance: 64, count: Math.min(objetivo - hechos, 6) })
      if (!posiciones.length) { sinEncontrar++; break }
      const bloques = posiciones.map(p => bot.blockAt(p)).filter(Boolean)
      try {
        await bot.collectBlock.collect(bloques, { ignoreNoPath: true })
      } catch (e) {
        if (/inventory|inventario|full/i.test(e.message)) throw new Error('inventario lleno')
        if (hechos === 0) throw e
        break
      }
      hechos += bloques.length
    }
    const res = diferencia(antes, inventario())
    if (sinEncontrar && hechos === 0) throw new Error(`no encuentro ${bloque} en 64 bloques a la redonda`)
    return `recolección terminada (${res})` + (hechos < objetivo ? `; no encontré más ${bloque} cerca` : '')
  },

  async buscar ({ bloque }) {
    const ids = idsBloques(bloque)
    if (!ids.length) throw new Error(`no conozco el bloque "${bloque}"`)
    const pos = bot.findBlocks({ matching: ids, maxDistance: 96, count: 5 })
    if (!pos.length) return `no hay ${bloque} en 96 bloques a la redonda`
    return pos.map(p => `${bot.blockAt(p).name} en ${posTxt(p)} (a ${r1(p.distanceTo(bot.entity.position))} bloques)`).join('; ')
  },

  async minar ({ x, y, z }) {
    const pos = new Vec3(Number(x), Number(y), Number(z))
    const b = bot.blockAt(pos)
    if (!b || b.name === 'air') throw new Error('ahí no hay ningún bloque')
    await bot.pathfinder.goto(new goals.GoalLookAtBlock(pos, bot.world))
    if (bot.tool) await bot.tool.equipForBlock(b, {})
    await bot.dig(b)
    return `he picado ${b.name} en ${posTxt(pos)}`
  },

  async colocar ({ bloque, x, y, z }) {
    const it = itemInventario(bloque)
    if (!it) throw new Error(`no tengo ${bloque} en el inventario`)
    let pos
    if (x !== undefined && x !== null && y !== undefined && y !== null && z !== undefined && z !== null) {
      pos = await colocarEn(new Vec3(Number(x), Number(y), Number(z)), it)
    } else {
      pos = await colocarCerca(it)
    }
    return `he colocado ${it.name} en ${posTxt(pos)}`
  },

  async craftear ({ item, cantidad }) {
    const cand = candidatosItem(item)
    if (!cand.length) throw new Error(`no conozco el objeto "${item}"`)
    const quiero = Math.max(1, Math.min(Number(cantidad) || 1, 256))
    let elegido = null
    let receta = null
    let conMesa = false
    for (const c of cand) {
      let r = bot.recipesFor(c.id, null, 1, null)
      if (r.length) { elegido = c; receta = r[0]; break }
      r = bot.recipesFor(c.id, null, 1, true)
      if (r.length) { elegido = c; receta = r[0]; conMesa = true; break }
    }
    if (!receta) {
      const todas = bot.recipesAll(cand[0].id, null, true)
      if (!todas.length) throw new Error(`${cand[0].name} no se puede craftear`)
      throw new Error(`faltan ingredientes para ${cand[0].name}. La receta necesita: ${describirReceta(todas[0])}`)
    }
    let mesa = null
    if (conMesa) {
      mesa = await asegurarBloqueCerca('crafting_table')
      if (!mesa) throw new Error(`${elegido.name} necesita una mesa de trabajo (crafting_table) y no hay ninguna cerca ni en el inventario`)
      await irCerca(mesa.position, 2)
    }
    const porVez = receta.result.count || 1
    let veces = Math.ceil(quiero / porVez)
    const antes = inventario()
    // si no hay material para todas, hacer las que se pueda
    while (veces > 0 && bot.recipesFor(elegido.id, null, veces * porVez, mesa).length === 0) veces--
    if (veces === 0) throw new Error(`no hay material suficiente. La receta necesita: ${describirReceta(receta)}`)
    await bot.craft(receta, veces, mesa)
    return `crafteado: ${diferencia(antes, inventario())}`
  },

  async fundir ({ item, cantidad }) {
    const it = itemInventario(item)
    if (!it) throw new Error(`no tengo ${item} para fundir`)
    const n = Math.max(1, Math.min(Number(cantidad) || it.count, it.count, 64))
    const combustibles = ['coal', 'charcoal', 'coal_block', 'oak_planks', 'spruce_planks', 'birch_planks',
      'jungle_planks', 'acacia_planks', 'dark_oak_planks', 'mangrove_planks', 'cherry_planks', 'oak_log',
      'spruce_log', 'birch_log', 'stick']
    const comb = combustibles.map(c => bot.inventory.items().find(i => i.name === c && i.name !== it.name)).find(Boolean)
    if (!comb) throw new Error('no tengo combustible (coal, charcoal, tablones o troncos)')
    const antes = inventario()
    const horno = await asegurarBloqueCerca('furnace')
    if (!horno) throw new Error('no hay horno (furnace) cerca ni en el inventario; craftea uno con 8 cobblestone')
    await irCerca(horno.position, 2)
    const f = await bot.openFurnace(horno)
    try {
      const porComb = comb.name.includes('coal') || comb.name === 'charcoal' ? 8 : (comb.name === 'stick' ? 0.5 : 1.5)
      const necesita = Math.min(comb.count, Math.ceil(n / porComb))
      if (!f.fuelItem()) await f.putFuel(comb.type, null, necesita)
      await f.putInput(it.type, null, n)
      const limite = Date.now() + n * 11000 + 5000
      let sacados = 0
      while (sacados < n && Date.now() < limite) {
        await esperar(1500)
        if (f.outputItem()) {
          const o = await f.takeOutput()
          sacados += o ? o.count : 0
        }
      }
    } finally {
      f.close()
    }
    return `fundido: ${diferencia(antes, inventario())}`
  },

  async equipar ({ item }) {
    const it = itemInventario(item)
    if (!it) throw new Error(`no tengo ${item}`)
    let destino = 'hand'
    if (/helmet/.test(it.name)) destino = 'head'
    else if (/chestplate|elytra/.test(it.name)) destino = 'torso'
    else if (/leggings/.test(it.name)) destino = 'legs'
    else if (/boots/.test(it.name)) destino = 'feet'
    else if (it.name === 'shield') destino = 'off-hand'
    await bot.equip(it, destino)
    return `equipado ${it.name}`
  },

  async atacar ({ objetivo }) {
    const n = norm(objetivo)
    const tipo = ALIAS_ENTIDADES[n] || conGuiones(n)
    const ent = bot.nearestEntity(e => {
      if (e === bot.entity || !e.position || e.position.distanceTo(bot.entity.position) > 32) return false
      if (e.type === 'player') return e.username && e.username.toLowerCase().includes(n)
      return e.name === tipo || (e.name && e.name.includes(tipo))
    })
    if (!ent) throw new Error(`no veo ningún "${objetivo}" cerca (32 bloques)`)
    const arma = mejorArma()
    if (arma) await bot.equip(arma, 'hand')
    bot.pvp.attack(ent)
    const limite = Date.now() + 45000
    while (Date.now() < limite) {
      await esperar(500)
      if (!ent.isValid || !bot.entities[ent.id]) return `${ent.name || ent.username} eliminado`
      if (!bot.pvp.target) break
    }
    bot.pvp.stop()
    return `dejé de atacar a ${ent.name || ent.username}`
  },

  async comer () {
    if (bot.food >= 20) return 'no tengo hambre (comida 20/20)'
    const comidas = mcData.foodsByName || {}
    const it = bot.inventory.items().filter(i => comidas[i.name] && !['rotten_flesh', 'spider_eye', 'poisonous_potato', 'pufferfish'].includes(i.name))
      .sort((a, b) => (comidas[b.name].foodPoints || 0) - (comidas[a.name].foodPoints || 0))[0]
    if (!it) throw new Error('no tengo comida en el inventario')
    await bot.equip(it, 'hand')
    await bot.consume()
    return `he comido ${it.name} (comida ${bot.food}/20)`
  },

  async dar ({ item, cantidad, jugador }) {
    const it = itemInventario(item)
    if (!it) throw new Error(`no tengo ${item}`)
    const pl = buscarJugador(jugador || cfg.dueno)
    await irCerca(pl.entity.position, 2)
    await bot.lookAt(pl.entity.position.offset(0, 1.6, 0))
    const n = Math.min(Number(cantidad) || it.count, inventario()[it.name] || it.count)
    await bot.toss(it.type, null, n)
    return `le he dado ${n} ${it.name} a ${pl.username}`
  },

  async tirar ({ item, cantidad }) {
    const it = itemInventario(item)
    if (!it) throw new Error(`no tengo ${item}`)
    const n = Math.min(Number(cantidad) || it.count, inventario()[it.name] || it.count)
    await bot.toss(it.type, null, n)
    return `he tirado ${n} ${it.name}`
  },

  async guardar ({ item, cantidad }) {
    const cofre = bot.findBlock({ matching: ['chest', 'trapped_chest', 'barrel'].map(n => mcData.blocksByName[n]).filter(Boolean).map(b => b.id), maxDistance: 32 })
    if (!cofre) throw new Error('no hay ningún cofre en 32 bloques')
    await irCerca(cofre.position, 2)
    const c = await bot.openContainer(cofre)
    const antes = inventario()
    try {
      if (!item || ['todo', 'all', 'todo el inventario'].includes(norm(item))) {
        for (const it of bot.inventory.items()) {
          if (/_pickaxe|_sword|_axe|_shovel|_hoe/.test(it.name)) continue
          await c.deposit(it.type, null, it.count)
        }
      } else {
        const it = itemInventario(item)
        if (!it) throw new Error(`no tengo ${item}`)
        await c.deposit(it.type, null, Math.min(Number(cantidad) || antes[it.name], antes[it.name]))
      }
    } finally { c.close() }
    return `guardado en el cofre: ${diferencia(antes, inventario())}`
  },

  async sacar ({ item, cantidad }) {
    const cofre = bot.findBlock({ matching: ['chest', 'trapped_chest', 'barrel'].map(n => mcData.blocksByName[n]).filter(Boolean).map(b => b.id), maxDistance: 32 })
    if (!cofre) throw new Error('no hay ningún cofre en 32 bloques')
    await irCerca(cofre.position, 2)
    const c = await bot.openContainer(cofre)
    const antes = inventario()
    try {
      const n = conGuiones(ALIAS_ITEMS[norm(item)] || item)
      const it = c.containerItems().find(i => i.name === n) || c.containerItems().find(i => i.name.includes(n.replace(/^_+|_+$/g, '')))
      if (!it) throw new Error(`el cofre no tiene ${item}. Contiene: ${[...new Set(c.containerItems().map(i => i.name))].join(', ') || 'nada'}`)
      await c.withdraw(it.type, null, Math.min(Number(cantidad) || it.count, it.count))
    } finally { c.close() }
    return `sacado del cofre: ${diferencia(antes, inventario())}`
  },

  async dormir () {
    const camas = mcData.blocksArray.filter(b => b.name.endsWith('_bed')).map(b => b.id)
    const cama = bot.findBlock({ matching: camas, maxDistance: 48 })
    if (!cama) throw new Error('no hay ninguna cama cerca')
    await irCerca(cama.position, 2)
    await bot.sleep(cama)
    return 'durmiendo'
  },

  async mirar ({ jugador, x, y, z }) {
    if (jugador) {
      const pl = buscarJugador(jugador)
      await bot.lookAt(pl.entity.position.offset(0, 1.6, 0))
      return `mirando a ${pl.username}`
    }
    await bot.lookAt(new Vec3(Number(x), Number(y), Number(z)))
    return 'mirando'
  },

  async saltar () {
    bot.setControlState('jump', true)
    await esperar(400)
    bot.setControlState('jump', false)
    return 'saltado'
  },

  async _reiniciar () {
    cancelacionPendiente = false
    return 'ok'
  }
}

const TIEMPOS = { recolectar: 240000, craftear: 60000, fundir: 400000, ir_a: 180000, ir_a_jugador: 120000, atacar: 60000 }

async function ejecutar (cuerpo) {
  if (!bot || !conectado) return { ok: false, mensaje: 'el bot no está conectado al mundo' }
  const nombre = String(cuerpo.accion || '').toLowerCase()
  const fn = ACCIONES[nombre]
  if (!fn) return { ok: false, mensaje: `acción desconocida "${nombre}". Válidas: ${Object.keys(ACCIONES).filter(a => !a.startsWith('_')).join(', ')}` }
  if (nombre !== 'seguir' && nombre !== 'parar' && nombre !== '_reiniciar' && siguiendo) detenerMovimiento()
  try {
    const mensaje = await conCancelacion(nombre, () => fn(cuerpo), TIEMPOS[nombre] || 90000)
    return { ok: true, mensaje }
  } catch (e) {
    return { ok: false, mensaje: (e && e.message) ? e.message : String(e) }
  }
}

// ------------------------------------------------------------- estado ---
const IGNORAR = new Set(['air', 'cave_air', 'void_air'])
const INTERESANTES = /(_log|_ore|crafting_table|furnace|chest|_bed|barrel|water|lava|sand|gravel|clay|sugar_cane|wheat|pumpkin|melon)$/

function estado () {
  if (!bot || !conectado || !bot.entity) {
    return { conectado: false, error: ultimoError, cancelacion_pendiente: cancelacionPendiente }
  }
  const p = bot.entity.position
  const jugadores = Object.values(bot.players)
    .filter(pl => pl.username !== bot.username)
    .map(pl => pl.entity
      ? { nombre: pl.username, distancia: r1(pl.entity.position.distanceTo(p)), pos: posTxt(pl.entity.position) }
      : { nombre: pl.username, distancia: null })
  const criaturas = {}
  for (const e of Object.values(bot.entities)) {
    if (e === bot.entity || !e.position || ['player', 'object', 'orb', 'global', 'projectile', 'other'].includes(e.type)) continue
    const d = e.position.distanceTo(p)
    if (d > 24 || !e.name) continue
    if (!criaturas[e.name] || criaturas[e.name].distancia > d) criaturas[e.name] = { distancia: r1(d), cuantos: (criaturas[e.name] ? criaturas[e.name].cuantos : 0) + 1 }
    else criaturas[e.name].cuantos++
  }
  const bloques = {}
  try {
    const cerca = bot.findBlocks({ matching: (b) => b && !IGNORAR.has(b.name), maxDistance: 8, count: 2500 })
    for (const pos of cerca) {
      const b = bot.blockAt(pos)
      if (b) bloques[b.name] = (bloques[b.name] || 0) + 1
    }
  } catch (e) {}
  const utiles = {}
  try {
    const lejos = bot.findBlocks({ matching: (b) => b && INTERESANTES.test(b.name), maxDistance: 40, count: 400 })
    for (const pos of lejos) {
      const b = bot.blockAt(pos)
      if (!b) continue
      const d = r1(pos.distanceTo(p))
      if (!utiles[b.name] || utiles[b.name].distancia > d) utiles[b.name] = { distancia: d, pos: posTxt(pos) }
    }
  } catch (e) {}
  const tiempo = bot.time ? bot.time.timeOfDay : 0
  return {
    conectado: true,
    nombre: bot.username,
    version: bot.version,
    posicion: posTxt(p),
    dimension: bot.game ? bot.game.dimension : '',
    salud: Math.round(bot.health || 0),
    comida: Math.round(bot.food || 0),
    momento: (tiempo < 12500 || tiempo > 23500) ? 'día' : 'noche',
    en_mano: bot.heldItem ? bot.heldItem.name : 'nada',
    inventario: inventario(),
    huecos_libres: bot.inventory.emptySlotCount ? bot.inventory.emptySlotCount() : null,
    jugadores,
    criaturas,
    bloques_alrededor: Object.fromEntries(Object.entries(bloques).sort((a, b) => b[1] - a[1]).slice(0, 18)),
    bloques_utiles: utiles,
    siguiendo,
    accion_en_curso: accionActual ? accionActual.nombre : null,
    cancelacion_pendiente: cancelacionPendiente
  }
}

// -------------------------------------------------------------- chat ---
function alChat (usuario, mensaje, privado) {
  if (!bot || usuario === bot.username) return
  if (cfg.dueno && usuario.toLowerCase() !== String(cfg.dueno).toLowerCase()) return
  const texto = String(mensaje || '').trim()
  let orden = null
  if (privado) {
    orden = texto
  } else {
    for (const p of [cfg.prefijo, bot.username].filter(Boolean)) {
      if (texto.toLowerCase().startsWith(p.toLowerCase())) {
        const resto = texto.slice(p.length)
        if (/^[\s,:!.]/.test(resto)) { orden = resto.replace(/^[\s,:!.]+/, '').trim(); break }
      }
    }
  }
  if (!orden) return
  log(`Orden de ${usuario}: ${orden}`)
  if (/^(para|parar|paro|stop|detente|alto|quieto|cancela|cancelar|basta)\b/i.test(orden)) {
    cancelarTodo(`cancelado por ${usuario}`)
    cancelacionPendiente = true
    mensajes.push({ tipo: 'parar', jugador: usuario })
    bot.chat('Vale, paro.')
    return
  }
  mensajes.push({ tipo: 'orden', jugador: usuario, texto: orden })
}

function textoRazon (r) {
  if (typeof r === 'string') return r
  try { return JSON.stringify(r) } catch (e) { return String(r) }
}

// --------------------------------------------------------- conexión ---
function crearBot () {
  intentos++
  const opciones = {
    host: cfg.host,
    port: Number(cfg.puerto),
    username: cfg.usuario,
    auth: cfg.auth || 'offline',
    checkTimeoutInterval: 60000
  }
  if (cfg.version && cfg.version !== 'auto') opciones.version = cfg.version
  if (opciones.auth === 'microsoft') {
    opciones.profilesFolder = path.join(__dirname, 'cache_auth')
    opciones.onMsaCode = (d) => log(`INICIO DE SESIÓN MICROSOFT: abre ${d.verification_uri} e introduce el código ${d.user_code}`)
  }
  log(`Conectando a ${cfg.host}:${cfg.puerto} como ${cfg.usuario} (${opciones.auth})...`)
  bot = mineflayer.createBot(opciones)
  bot.loadPlugin(pathfinder)
  bot.loadPlugin(collectBlock)
  bot.loadPlugin(pvp)

  bot.once('spawn', () => {
    mcData = require('minecraft-data')(bot.version)
    const mov = new Movements(bot)
    mov.allowParkour = true
    mov.allowSprinting = true
    for (const n of NO_ROMPER) if (mcData.blocksByName[n]) mov.blocksCantBreak.add(mcData.blocksByName[n].id)
    for (const b of mcData.blocksArray) if (b.name.endsWith('_bed') || b.name.endsWith('_door')) mov.blocksCantBreak.add(b.id)
    bot.pathfinder.setMovements(mov)
    conectado = true
    intentos = 0
    ultimoError = ''
    log(`CONECTADO como ${bot.username} · Minecraft ${bot.version} · posición ${posTxt(bot.entity.position)}`)
  })
  bot.on('chat', (u, m) => alChat(u, m, false))
  bot.on('whisper', (u, m) => alChat(u, m, true))
  bot.on('death', () => log('El bot ha muerto; reaparecerá.'))
  bot.on('kicked', (r) => { ultimoError = 'expulsado: ' + textoRazon(r); log('Expulsado del servidor:', textoRazon(r)) })
  bot.on('error', (e) => {
    ultimoError = e.message
    if (/ECONNREFUSED/.test(e.message)) log(`No hay ningún mundo/servidor en ${cfg.host}:${cfg.puerto}. ¿Has abierto el mundo en LAN y el puerto es correcto?`)
    else log('Error:', e.message)
  })
  bot.on('end', (r) => {
    conectado = false
    cancelarTodo('desconectado')
    log('Desconectado:', textoRazon(r))
    if (cfg.reconectar && !saliendo) {
      const espera = Math.min(60, 5 * intentos)
      log(`Reintentando en ${espera} s...`)
      setTimeout(crearBot, espera * 1000)
    }
  })
}

// ------------------------------------------------------ puente HTTP ---
function leerCuerpo (req) {
  return new Promise((resolve, reject) => {
    let datos = ''
    req.on('data', (c) => { datos += c; if (datos.length > 1e6) req.destroy() })
    req.on('end', () => { try { resolve(datos ? JSON.parse(datos) : {}) } catch (e) { reject(e) } })
    req.on('error', reject)
  })
}

const servidor = http.createServer(async (req, res) => {
  const responder = (codigo, obj) => {
    res.writeHead(codigo, { 'Content-Type': 'application/json; charset=utf-8' })
    res.end(JSON.stringify(obj))
  }
  try {
    const ruta = new URL(req.url, 'http://127.0.0.1').pathname
    if (req.method === 'GET' && ruta === '/salud') return responder(200, { ok: true, conectado })
    if (req.method === 'GET' && ruta === '/estado') return responder(200, estado())
    if (req.method === 'GET' && ruta === '/mensajes') { const m = mensajes; mensajes = []; return responder(200, { mensajes: m }) }
    if (req.method === 'POST' && ruta === '/parar') { cancelarTodo('cancelado'); return responder(200, { ok: true }) }
    if (req.method === 'POST' && ruta === '/accion') return responder(200, await ejecutar(await leerCuerpo(req)))
    if (req.method === 'POST' && ruta === '/salir') {
      responder(200, { ok: true })
      saliendo = true
      try { bot.quit('Hasta luego') } catch (e) {}
      setTimeout(() => process.exit(0), 600)
      return
    }
    responder(404, { ok: false, mensaje: 'ruta desconocida' })
  } catch (e) {
    responder(500, { ok: false, mensaje: e.message })
  }
})
servidor.on('error', (e) => { log('No se pudo abrir el puente:', e.message); process.exit(2) })
servidor.listen(Number(cfg.puerto_puente), '127.0.0.1', () => {
  log(`Puente listo en http://127.0.0.1:${cfg.puerto_puente}`)
  crearBot()
})
