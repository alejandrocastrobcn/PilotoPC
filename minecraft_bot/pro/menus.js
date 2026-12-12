'use strict'
// Menús de cofre (selector de juegos, tienda, mejoras), objetos con nombre y NPC con nombre o con letrero.
const { texto, norm, esperar, azar } = require('./util')

function nombreItem (it) {
  if (!it) return ''
  try {
    const d = it.nbt && it.nbt.value && it.nbt.value.display && it.nbt.value.display.value
    if (d && d.Name) return texto(d.Name.value)
  } catch (e) {}
  return texto(it.customName || it.displayName || it.name)
}

function loreItem (it) {
  if (!it) return []
  try {
    const d = it.nbt && it.nbt.value && it.nbt.value.display && it.nbt.value.display.value
    if (d && d.Lore) return (d.Lore.value.value || []).map(texto)
  } catch (e) {}
  return (it.customLore || []).map(texto)
}

const MONEDAS = [
  [/iron|hierro/, 'iron'], [/gold|oro/, 'gold'], [/diamond|diamante/, 'diamond'], [/emerald|esmeralda/, 'emerald']
]

/** «Cost: 4 Iron» / «Coste: 4 Hierro» / «Precio: 4 de hierro» → { n: 4, moneda: 'iron' } */
function coste (lore) {
  for (const l of lore) {
    const t = norm(l)
    const m = t.match(/(?:cost|coste|precio|price|cuesta)\s*:?\s*(\d+)\s*(?:de\s+)?([a-z]+)/)
    if (!m) continue
    for (const [re, mon] of MONEDAS) if (re.test(m[2])) return { n: Number(m[1]), moneda: mon }
  }
  return null
}

/** Objetos de la parte de arriba de un menú: [{ slot, nombre, lore, item }] */
function itemsVentana (win) {
  if (!win) return []
  const fin = win.inventoryStart != null ? win.inventoryStart : win.slots.length
  const r = []
  for (let i = 0; i < fin; i++) {
    const it = win.slots[i]
    if (!it) continue
    r.push({ slot: i, nombre: nombreItem(it), lore: loreItem(it), item: it })
  }
  return r
}

function tituloVentana (win) { return win ? texto(win.title) : '' }

function buscar (win, prueba) {
  const f = typeof prueba === 'function' ? prueba : (x) => prueba.test(norm(x.nombre))
  return itemsVentana(win).find(f) || null
}

function esperarVentana (bot, ms = 4000) {
  return new Promise((resolve) => {
    const t = setTimeout(() => { bot.removeListener('windowOpen', ok); resolve(null) }, ms)
    function ok (w) { clearTimeout(t); resolve(w) }
    bot.once('windowOpen', ok)
  })
}

/** Clic con un pequeño retraso humano. Devuelve la ventana que quede abierta después (puede ser otra). */
async function clic (bot, win, slot, boton = 0) {
  await esperar(azar(180, 420))
  const nueva = esperarVentana(bot, 1500)
  try { await bot.clickWindow(slot, boton, 0) } catch (e) {}
  const w = await nueva
  return w || bot.currentWindow || null
}

function cerrar (bot) {
  try { if (bot.currentWindow) bot.closeWindow(bot.currentWindow) } catch (e) {}
}

/** Usa (clic derecho) el objeto de la barra cuyo nombre encaja. Devuelve la ventana que abra, o null. */
async function usarObjeto (bot, re) {
  for (let s = 0; s < 9; s++) {
    const it = bot.inventory.slots[bot.inventory.hotbarStart + s]
    if (!it || !re.test(norm(nombreItem(it)))) continue
    bot.setQuickBarSlot(s)
    await esperar(azar(150, 350))
    const w = esperarVentana(bot, 3000)
    bot.activateItem()
    setTimeout(() => { try { bot.deactivateItem() } catch (e) {} }, 100)
    return await w
  }
  return null
}

function objetoEnBarra (bot, re) {
  for (let s = 0; s < 9; s++) {
    const it = bot.inventory.slots[bot.inventory.hotbarStart + s]
    if (it && re.test(norm(nombreItem(it)))) return { slot: s, item: it }
  }
  return null
}

/** Nombre visible de una entidad: su nombre propio o el letrero (soporte invisible) que tiene encima. */
function nombreEntidad (bot, e) {
  const propio = e.username || e.customName || (e.metadata && typeof e.metadata[2] === 'string' && e.metadata[2]) ||
    (e.metadata && e.metadata[2] && e.metadata[2].value) || ''
  if (propio && !/^(villager|armorstand|armor_stand)$/i.test(propio)) return texto(propio)
  const letreros = []
  for (const o of Object.values(bot.entities)) {
    if (o === e || !/armor_?stand/i.test(o.name || '') || !o.position || !e.position) continue
    const dx = Math.abs(o.position.x - e.position.x), dz = Math.abs(o.position.z - e.position.z), dy = o.position.y - e.position.y
    if (dx < 0.8 && dz < 0.8 && dy > -0.5 && dy < 3.5) {
      const n = texto((o.metadata && o.metadata[2]) || o.customName || '')
      if (n) letreros.push(n)
    }
  }
  return letreros.join(' · ')
}

/** NPC (aldeano, jugador falso o lo que sea) cuyo nombre o letrero encaja, el más cercano. */
function buscarNPC (bot, re, radio = 32) {
  let mejor = null
  let dMejor = Infinity
  for (const e of Object.values(bot.entities)) {
    if (e === bot.entity || !e.position || /armor_?stand|item|arrow|xp/i.test(e.name || '')) continue
    const d = e.position.distanceTo(bot.entity.position)
    if (d > radio) continue
    const n = norm(nombreEntidad(bot, e))
    if (n && re.test(n) && d < dMejor) { mejor = e; dMejor = d }
  }
  return mejor
}

/** Ir al NPC y abrirlo (clic derecho; si no abre nada, clic izquierdo como en algunos lobbies). */
async function abrirNPC (bot, npc, irA) {
  if (!npc) return null
  if (npc.position.distanceTo(bot.entity.position) > 3 && irA) await irA(npc.position, 2.5)
  await bot.lookAt(npc.position.offset(0, (npc.height || 1.8) * 0.85, 0), false)
  await esperar(azar(120, 300))
  let w = esperarVentana(bot, 2500)
  bot.activateEntity(npc)
  let r = await w
  if (r) return r
  w = esperarVentana(bot, 2500)
  bot.attack(npc)
  r = await w
  return r
}

module.exports = {
  nombreItem, loreItem, coste, itemsVentana, tituloVentana, buscar, esperarVentana, clic, cerrar,
  usarObjeto, objetoEnBarra, nombreEntidad, buscarNPC, abrirNPC
}
