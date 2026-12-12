'use strict'
// Utilidades del modo Jugador: textos sin colores, esperas cancelables, eventos para PilotoPC y diario.

const limpio = (s) => String(s == null ? '' : s).replace(/§./g, '').replace(/\s+/g, ' ').trim()

/** Texto plano de cualquier cosa que mande el servidor (ChatMessage, JSON, NBT de nombres...). */
function texto (x) {
  if (x == null) return ''
  if (typeof x === 'string') {
    const t = x.trim()
    if (t.startsWith('{') || t.startsWith('[') || t.startsWith('"')) {
      try { return texto(JSON.parse(t)) } catch (e) {}
    }
    return limpio(x)
  }
  if (typeof x.toString === 'function' && x.constructor && x.constructor.name === 'ChatMessage') return limpio(x.toString())
  if (Array.isArray(x)) return limpio(x.map(texto).join(''))
  if (typeof x === 'object') {
    if (x.type === 'string' && 'value' in x) return texto(x.value)
    let s = ''
    if (x.text != null) s += texto(x.text)
    if (x.translate) s += x.translate
    if (x.extra) s += x.extra.map(texto).join('')
    if (x.value != null && typeof x.value !== 'object') s += String(x.value)
    return limpio(s)
  }
  return limpio(String(x))
}

const esperar = (ms) => new Promise((r) => setTimeout(r, ms))
const azar = (a, b) => a + Math.random() * (b - a)
const r1 = (n) => Math.round(n * 10) / 10

class Cancelado extends Error {
  constructor (m) { super(m || 'cancelado'); this.cancelado = true }
}

/** Cola de eventos que PilotoPC recoge por HTTP (y un registro de texto). */
const eventos = []
let idEvento = 0
function evento (tipo, datos = {}) {
  const e = { ...datos, id: ++idEvento, t: Date.now(), tipo }   // el tipo del evento manda sobre los datos
  eventos.push(e)
  if (eventos.length > 500) eventos.splice(0, eventos.length - 500)
  return e
}
function eventosDesde (id) { return eventos.filter((e) => e.id > id) }

const log = (...a) => {
  const t = a.map((x) => (typeof x === 'string' ? x : JSON.stringify(x))).join(' ')
  console.log('[jugador]', t)
  evento('log', { texto: t })
}

/** Normaliza para comparar nombres de menús y objetos sin tildes ni mayúsculas. */
const norm = (s) => limpio(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')

module.exports = { limpio, texto, esperar, azar, r1, Cancelado, evento, eventosDesde, log, norm }
