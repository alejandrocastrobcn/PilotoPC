'use strict'
// Inventario: mejor espada, armadura, bloques para puentes, comida, objetos útiles.
const { nombreItem } = require('./menus')

const DANO = { wooden_sword: 4, golden_sword: 4, stone_sword: 5, iron_sword: 6, diamond_sword: 7, netherite_sword: 8,
  wooden_axe: 3, golden_axe: 3, stone_axe: 4, iron_axe: 5, diamond_axe: 6 }
const ARMADURA = { leather: 1, golden: 2, chainmail: 3, iron: 4, diamond: 5, netherite: 6 }
const PIEZAS = { helmet: 'head', chestplate: 'torso', leggings: 'legs', boots: 'feet' }
const SLOT_ARMADURA = { head: 5, torso: 6, legs: 7, feet: 8 }
// bloques que sirven para puentes (de más barato a más caro)
const BLOQUES = [/wool$/, /^(white_|orange_|magenta_|light_blue_|yellow_|lime_|pink_|gray_|light_gray_|cyan_|purple_|blue_|brown_|green_|red_|black_)?(stained_)?(hardened_)?clay$|terracotta$/,
  /planks$/, /^wood$/, /cobblestone$/, /^stone$/, /^dirt$|^grass$|grass_block/, /sandstone$/, /end_stone$|ender_stone$/, /obsidian$/]

function encantamiento (it, nombre) {
  try {
    const l = (it.nbt && it.nbt.value && (it.nbt.value.ench || it.nbt.value.Enchantments) && (it.nbt.value.ench || it.nbt.value.Enchantments).value.value) || []
    for (const e of l) {
      const id = e.id && e.id.value
      const lvl = e.lvl && e.lvl.value
      if (id === nombre || (nombre === 'sharpness' && id === 16) || (nombre === 'protection' && id === 0) || (nombre === 'power' && id === 48) ||
          (nombre === 'knockback' && id === 19) || String(id).endsWith(':' + nombre)) return lvl || 1
    }
  } catch (e) {}
  return 0
}

function valorArma (it) {
  if (!it) return 0
  const base = DANO[it.name] || (it.name === 'stick' && encantamiento(it, 'knockback') ? 1.5 : 0)
  return base ? base + 1.25 * encantamiento(it, 'sharpness') : 0
}

function mejorArma (bot) {
  let mejor = null
  for (const it of bot.inventory.items()) if (valorArma(it) > valorArma(mejor)) mejor = it
  return mejor
}

function valorArmadura (it) {
  if (!it) return 0
  const m = it.name.match(/^(\w+?)_(helmet|chestplate|leggings|boots)$/)
  if (!m) return 0
  return (ARMADURA[m[1]] || 0) * 10 + 4 * encantamiento(it, 'protection')
}

/** Se pone la mejor armadura que lleve en el inventario (Skywars: lo que encuentra en los cofres). */
async function ponerArmadura (bot) {
  let cambio = false
  for (const [pieza, destino] of Object.entries(PIEZAS)) {
    const puesta = bot.inventory.slots[SLOT_ARMADURA[destino]]
    let mejor = null
    for (const it of bot.inventory.items()) if (it.name.endsWith('_' + pieza) && valorArmadura(it) > valorArmadura(mejor)) mejor = it
    if (mejor && valorArmadura(mejor) > valorArmadura(puesta)) {
      try { await bot.equip(mejor, destino); cambio = true } catch (e) {}
    }
  }
  return cambio
}

function esBloque (it) { return it && BLOQUES.some((re) => re.test(it.name)) }

function bloques (bot) {
  let n = 0
  for (const it of bot.inventory.items()) if (esBloque(it)) n += it.count
  return n
}

function mejorBloque (bot) {
  for (const re of BLOQUES) {
    const it = bot.inventory.items().find((i) => re.test(i.name))
    if (it) return it
  }
  return null
}

async function empunar (bot, it) {
  if (!it) return false
  if (bot.heldItem && bot.heldItem.type === it.type && bot.heldItem.metadata === it.metadata) return true
  try { await bot.equip(it, 'hand'); return true } catch (e) { return false }
}

const buscar = (bot, re) => bot.inventory.items().find((i) => re.test(i.name))
const contar = (bot, re) => bot.inventory.items().filter((i) => re.test(i.name)).reduce((a, i) => a + i.count, 0)

function comida (bot) {
  const orden = [/golden_apple/, /cooked_beef|steak|cooked_porkchop|cooked_chicken|cooked_mutton|bread|baked_potato|cooked_fish|cooked_cod|cooked_salmon/, /apple|carrot|melon|cookie|beef|porkchop|chicken|potato/]
  for (const re of orden.slice(1)) { const it = buscar(bot, re); if (it) return it }
  return null
}

function resumen (bot) {
  return {
    arma: mejorArma(bot) ? mejorArma(bot).name : null,
    bloques: bloques(bot),
    hierro: contar(bot, /^iron_ingot$/), oro: contar(bot, /^gold_ingot$/), diamantes: contar(bot, /^diamond$/), esmeraldas: contar(bot, /^emerald$/),
    manzanas: contar(bot, /golden_apple/), arco: !!buscar(bot, /^bow$/), flechas: contar(bot, /^arrow$/),
    perlas: contar(bot, /ender_pearl/), bolas: contar(bot, /fire_charge|fireball/), tnt: contar(bot, /^tnt$/),
    proyectiles: contar(bot, /snowball|^egg$/), agua: !!buscar(bot, /water_bucket/),
    pico: (buscar(bot, /pickaxe/) || {}).name || null, hacha: (buscar(bot, /_axe$/) || {}).name || null, tijeras: !!buscar(bot, /shears/),
    armadura: [5, 6, 7, 8].map((s) => bot.inventory.slots[s] ? bot.inventory.slots[s].name.split('_')[0] : null)
  }
}

module.exports = { mejorArma, valorArma, ponerArmadura, valorArmadura, bloques, mejorBloque, esBloque, empunar, buscar, contar, comida, resumen, encantamiento, nombreItem }
