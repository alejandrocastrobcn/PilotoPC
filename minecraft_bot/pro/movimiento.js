'use strict'
/*
 * Movimiento del modo Jugador: andar sin caerse al vacío, hacer puentes (godbridge o agachado, como una persona),
 * subir en pilar y salvarse poniendo un bloque si le tiran.
 * Todo a velocidad humana: la cámara gira con un límite por tick y los bloques se ponen mirando a su cara.
 */
const { Vec3 } = require('vec3')
const { goals } = require('mineflayer-pathfinder')
const inv = require('./inventario')
const { esperar, azar } = require('./util')

const RAD = Math.PI / 180
const ALCANCE_BLOQUE = 4.5

const solido = (b) => !!b && b.boundingBox === 'block'
const peligroso = (b) => !!b && /lava|fire|cactus/.test(b.name)
const libre = (b) => !b || b.boundingBox === 'empty'

function difAngulo (a, b) {   // a - b en (-π, π]
  let d = (a - b) % (2 * Math.PI)
  if (d <= -Math.PI) d += 2 * Math.PI
  else if (d > Math.PI) d -= 2 * Math.PI
  return d
}

/** yaw de mineflayer para mirar en la dirección (dx, dz) */
const yawHacia = (dx, dz) => Math.atan2(-dx, -dz)

class Movimiento {
  constructor (bot, opciones = {}) {
    this.bot = bot
    this.log = opciones.log || (() => {})
    // puente: 'god' (de frente, godbridge), 'rapido' (de espaldas, suelta el sneak en medio) o 'seguro'
    this.modoPuente = opciones.puente || (opciones.rapido ? 'rapido' : 'seguro')
    this.giroMax = opciones.giroMax || 28 // grados por tick como mucho (≈ 560°/s, una persona rápida)
    this.clutch = opciones.clutch !== false
    this.ultimoSuelo = null
    this.cayendo = 0
    this.colocando = false
    this.puenteando = false
    this.stats = { bloques: 0, clutches: 0, clutchFallidos: 0, caidas: 0 }
    this._tick = () => { try { this.vigilar() } catch (e) {} }
    bot.on('physicsTick', this._tick)
  }

  cerrar () { this.bot.removeListener('physicsTick', this._tick); this.soltar() }

  soltar () {
    const b = this.bot
    for (const c of ['forward', 'back', 'left', 'right', 'jump', 'sprint', 'sneak']) b.setControlState(c, false)
  }

  // ------------------------------------------------------------ cámara ---
  /** Gira la cámara hacia (yaw, pitch) sin pasar de giroMax grados en este tick. Devuelve lo que falta (grados). */
  girar (yaw, pitch, max = this.giroMax) {
    const e = this.bot.entity
    const dy = difAngulo(yaw, e.yaw)
    const dp = pitch - e.pitch
    const lim = max * RAD * azar(0.75, 1)
    const ny = e.yaw + Math.max(-lim, Math.min(lim, dy))
    const np = e.pitch + Math.max(-lim, Math.min(lim, dp))
    this.bot.look(ny, Math.max(-Math.PI / 2, Math.min(Math.PI / 2, np)), true)
    return Math.max(Math.abs(dy), Math.abs(dp)) / RAD
  }

  angulosA (punto) {
    const e = this.bot.entity
    const d = punto.minus(e.position.offset(0, e.eyeHeight || 1.62, 0))
    return { yaw: yawHacia(d.x, d.z), pitch: Math.atan2(d.y, Math.sqrt(d.x * d.x + d.z * d.z)) }
  }

  /** Mira un punto girando poco a poco; termina cuando está a menos de `tolerancia` grados. */
  async mirar (punto, { tolerancia = 3, maxTicks = 20 } = {}) {
    for (let i = 0; i < maxTicks; i++) {
      const a = this.angulosA(punto)
      if (this.girar(a.yaw, a.pitch) <= tolerancia) return true
      await this.bot.waitForTicks(1)
    }
    return false
  }

  // ------------------------------------------------------------ suelo ---
  /** Bloques hasta el suelo por debajo de `pos` (null si no hay en `prof` bloques: vacío). */
  distSuelo (pos, prof = 24) {
    const x = Math.floor(pos.x); const z = Math.floor(pos.z)
    const y0 = Math.floor(pos.y)
    for (let dy = 0; dy <= prof; dy++) {
      const b = this.bot.blockAt(new Vec3(x, y0 - dy, z))
      if (b === null) return null   // trozo sin cargar: mejor pensar que es vacío
      if (peligroso(b)) return null
      if (solido(b) && dy > 0) return dy - 1 + (pos.y - y0)
      if (solido(b) && dy === 0 && pos.y - y0 > 0.99) return 0
    }
    return null
  }

  /** ¿Se puede pisar (x,z) a la altura de los pies sin caer más de `caida` bloques? Mira toda la caja del jugador. */
  pisable (pos, caida = 3) {
    for (const [ox, oz] of [[0, 0], [0.29, 0.29], [-0.29, 0.29], [0.29, -0.29], [-0.29, -0.29]]) {
      const d = this.distSuelo(new Vec3(pos.x + ox, pos.y, pos.z + oz), caida + 1)
      if (d !== null && d <= caida) return true
    }
    return false
  }

  /** ¿Hay vacío debajo de esa posición (o caída mortal)? */
  vacioEn (pos, prof = 20) { return this.distSuelo(pos, prof) === null }

  /** Bloque sólido sobre el que está (aunque sea con medio pie). */
  apoyo () {
    const p = this.bot.entity.position
    const cands = [[0, 0], [0.3, 0.3], [-0.3, 0.3], [0.3, -0.3], [-0.3, -0.3], [0.3, 0], [-0.3, 0], [0, 0.3], [0, -0.3]]
    for (const [ox, oz] of cands) {
      const b = this.bot.blockAt(new Vec3(Math.floor(p.x + ox), Math.floor(p.y - 0.5), Math.floor(p.z + oz)))
      if (solido(b)) return b
    }
    return null
  }

  // ------------------------------------------------------------ vigilar ---
  vigilar () {
    const b = this.bot
    const e = b.entity
    if (!e || !b.game || b.game.gameMode === 'spectator' || b.game.gameMode === 'creative') return
    this.tick = (this.tick || 0) + 1
    if (this.agacharHasta && this.tick >= this.agacharHasta) {
      this.agacharHasta = 0
      if (!this.puenteando) b.setControlState('sneak', false)
    }
    if (e.onGround) {
      const ap = this.apoyo()
      if (ap) this.ultimoSuelo = { pos: e.position.clone(), bloque: ap.position.clone(), t: Date.now() }
      if (this.cayendo && this.cadena) {
        // aterrizado en un bloque suelto: agachado un momento para no resbalar fuera (lo que hace cualquiera)
        b.setControlState('sneak', true)
        this.agacharHasta = this.tick + 10
        this.stats.clutches++
        this.log('¡Me he salvado del vacío!')
      }
      this.cayendo = 0
      this.cadena = null
      this.puestos = new Set()
      return
    }
    if (!this.clutch) return
    this.cayendo++
    if (this.cayendo > 40 || this.colocando) return
    // ¿va a caer al vacío? (no basta con estar en el aire: un salto normal aterriza en suelo)
    const nivel = this.ultimoSuelo ? this.ultimoSuelo.bloque.y : Math.floor(e.position.y) - 1
    const caida = this.prediccion(Math.min(nivel + 1, e.position.y))
    if (!this.vacioEn(e.position, 28) && !this.vacioEn(caida, 28)) return
    if (this.distSuelo(caida, 28) !== null) return
    if (this.tick - (this.ultimoClutch || -9) < 2) return   // ritmo de persona: un bloque cada 2 ticks como mucho
    this.salvarse()
  }

  /** Dónde estará (en horizontal) cuando sus pies bajen a `y` (física de 1.8: rozamiento 0.91 en el aire, gravedad 0.08). */
  prediccion (y, maxTicks = 30) {
    const e = this.bot.entity
    const p = e.position.clone()
    const v = e.velocity.clone()
    for (let t = 0; t < maxTicks; t++) {
      p.x += v.x; p.y += v.y; p.z += v.z
      v.x *= 0.91; v.z *= 0.91
      v.y = (v.y - 0.08) * 0.98
      if (v.y < 0 && p.y <= y) break
    }
    return p
  }

  /**
   * Cayendo al vacío: va poniendo bloques desde el borde hacia donde va a caer, uno cada 2 ticks,
   * mirando a la cara de cada bloque (lo que hace una persona cuando la empujan). Sin borde: perla.
   */
  salvarse () {
    const b = this.bot
    const e = b.entity
    const bloque = inv.mejorBloque(b)
    if (!bloque) return this.perla()
    const ojo = e.position.offset(0, e.eyeHeight || 1.62, 0)
    let nivel = this.ultimoSuelo ? this.ultimoSuelo.bloque.y : Math.floor(e.position.y) - 1
    if (e.position.y < nivel + 1 - 0.05) nivel = Math.floor(e.position.y) - 1
    const meta = this.prediccion(nivel + 1)
    const centro = (c) => new Vec3(c.x + 0.5, c.y, c.z + 0.5)
    const dh = (c, m) => Math.hypot(c.x + 0.5 - m.x, c.z + 0.5 - m.z)
    const firme = (c) => solido(b.blockAt(c)) || (this.puestos && this.puestos.has(c.toString()))
    // extremo desde el que seguir: el último bloque de la cadena o el bloque firme más cercano a la meta
    let ext = this.cadena && this.cadena.y === nivel ? this.cadena.fin : null
    if (!ext) {
      for (let dx = -5; dx <= 5; dx++) {
        for (let dz = -5; dz <= 5; dz++) {
          const c = new Vec3(Math.floor(meta.x) + dx, nivel, Math.floor(meta.z) + dz)
          if (!solido(b.blockAt(c)) || !libre(b.blockAt(c.offset(0, 1, 0)))) continue
          if (centro(c).offset(0, 0.5, 0).distanceTo(ojo) > ALCANCE_BLOQUE + 0.7) continue
          if (!ext || dh(c, meta) < dh(ext, meta)) ext = c
        }
      }
    }
    if (!ext) { if (!this.salvarseDebajo(bloque)) this.perla(); return }
    if (dh(ext, meta) < 0.75) return   // la cadena ya está debajo de donde caerá
    // siguiente casilla: la vecina en cruz del extremo que más se acerca a donde caerá
    let sig = null
    for (const d of [new Vec3(1, 0, 0), new Vec3(-1, 0, 0), new Vec3(0, 0, 1), new Vec3(0, 0, -1)]) {
      const c = ext.plus(d)
      if (firme(c) || !libre(b.blockAt(c))) continue
      if (!sig || dh(c, meta) < dh(sig.c, meta)) sig = { c, d }
    }
    if (!sig || dh(sig.c, meta) >= dh(ext, meta)) return
    const cara = ext.offset(0.5 + sig.d.x * 0.5, 0.5, 0.5 + sig.d.z * 0.5)
    if (cara.distanceTo(ojo) > ALCANCE_BLOQUE) { if (!this.salvarseDebajo(bloque)) this.perla(); return }
    // no ponerlo dentro del propio cuerpo
    const pie = e.position
    if (nivel + 1 > pie.y + 0.01 && Math.abs(sig.c.x + 0.5 - pie.x) < 0.8 && Math.abs(sig.c.z + 0.5 - pie.z) < 0.8) return
    this.colocar(bloque, { position: ext }, sig.d, cara)
    this.cadena = { y: nivel, fin: sig.c }
    if (!this.puestos) this.puestos = new Set()
    this.puestos.add(sig.c.toString())
  }

  colocar (bloque, ref, cara, punto) {
    const b = this.bot
    this.colocando = true
    this.ultimoClutch = this.tick
    const a = this.angulosA(punto)
    const listo = b.heldItem && b.heldItem.type === bloque.type ? Promise.resolve() : inv.empunar(b, bloque)
    listo.then(() => {
      b.look(a.yaw, a.pitch, true)
      this.colocando = false   // el siguiente bloque no espera a la respuesta del servidor (va en orden)
      return b._placeBlockWithOptions(ref, cara, { forceLook: 'ignore', swingArm: 'right' })
    }).then(() => { this.stats.bloques++ }).catch(() => { this.stats.clutchFallidos++ }).finally(() => { this.colocando = false })
  }

  /** Ya por debajo del borde: un bloque justo bajo los pies apoyado en cualquier lado que tenga a mano. */
  salvarseDebajo (bloque) {
    const b = this.bot
    const e = b.entity
    const ojo = e.position.offset(0, e.eyeHeight || 1.62, 0)
    const pie = e.position
    let mejor = null
    for (const f of [pie, pie.plus(e.velocity.scaled(2))]) {
      for (const dy of [1, 2]) {
        for (const [ox, oz] of [[0, 0], [0.3, 0.3], [-0.3, 0.3], [0.3, -0.3], [-0.3, -0.3]]) {
          const c = new Vec3(Math.floor(f.x + ox), Math.floor(f.y) - dy, Math.floor(f.z + oz))
          if (!libre(b.blockAt(c)) || c.y + 1 > pie.y + 0.01) continue
          for (const cara of [new Vec3(1, 0, 0), new Vec3(-1, 0, 0), new Vec3(0, 0, 1), new Vec3(0, 0, -1), new Vec3(0, 1, 0)]) {
            const ref = c.minus(cara)
            if (!solido(b.blockAt(ref))) continue
            const punto = ref.offset(0.5 + cara.x * 0.5, 0.5 + cara.y * 0.5, 0.5 + cara.z * 0.5)
            if (punto.distanceTo(ojo) > ALCANCE_BLOQUE) continue
            const puntos = Math.abs(c.x + 0.5 - pie.x) + Math.abs(c.z + 0.5 - pie.z) + dy * 0.6
            if (!mejor || puntos < mejor.puntos) mejor = { ref, cara, punto, puntos, c }
          }
        }
      }
    }
    if (!mejor) return false
    this.colocar(bloque, { position: mejor.ref }, mejor.cara, mejor.punto)
    this.cadena = { y: mejor.c.y, fin: mejor.c }
    return true
  }

  perla () {
    const b = this.bot
    const e = b.entity
    const perla = inv.buscar(b, /ender_pearl/)
    if (!perla || !this.ultimoSuelo || this.perlaTirada || this.cayendo < 4) return false
    this.perlaTirada = true
    setTimeout(() => { this.perlaTirada = false }, 4000)
    const destino = this.ultimoSuelo.bloque.offset(0.5, 1, 0.5)
    inv.empunar(b, perla).then(() => {
      const dist = destino.distanceTo(e.position)
      const a = this.angulosA(destino.offset(0, Math.min(8, dist * 0.18), 0))
      b.look(a.yaw, a.pitch, true)
      b.activateItem()
      this.log('Tiro una perla para volver.')
    }).catch(() => {})
    return true
  }

  // ------------------------------------------------------------ caminar ---
  /** Ir a un sitio andando por suelo firme (pathfinder sin saltos sobre el vacío). */
  async ir (pos, { rango = 1.5, tiempo = 20000 } = {}) {
    const b = this.bot
    const meta = new goals.GoalNear(pos.x, pos.y, pos.z, rango)
    let reloj
    try {
      await Promise.race([
        b.pathfinder.goto(meta),
        new Promise((resolve, reject) => { reloj = setTimeout(() => reject(new Error('tiempo')), tiempo) })
      ])
      return true
    } catch (e) {
      b.pathfinder.setGoal(null)
      return false
    } finally { clearTimeout(reloj) }
  }

  /** Celdas de suelo conectadas a donde está (BFS por superficie, sin vacío). */
  sueloConectado (max = 2500) {
    const b = this.bot
    const ap = this.apoyo()
    if (!ap) return []
    const vistos = new Set([ap.position.toString()])
    const cola = [ap.position]
    const out = []
    while (cola.length && out.length < max) {
      const c = cola.shift()
      out.push(c)
      for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        for (const dy of [0, 1, -1]) {
          const n = c.offset(dx, dy, dz)
          const k = n.toString()
          if (vistos.has(k)) continue
          if (!solido(b.blockAt(n)) || !libre(b.blockAt(n.offset(0, 1, 0))) || !libre(b.blockAt(n.offset(0, 2, 0)))) continue
          if (dy === 1 && !libre(b.blockAt(c.offset(0, 3, 0)))) continue
          vistos.add(k)
          cola.push(n)
          break
        }
      }
    }
    return out
  }

  /**
   * Llegar a un sitio aunque haya vacío en medio: anda hasta el borde más cercano y hace puente
   * (godbridge, rápido o seguro según el estilo). Si el godbridge sale mal, sigue con el puente seguro.
   * Devuelve { ok, motivo, bloques }.
   */
  async llegar (destino, { rango = 2, cancelar = () => false, maxBloques = 80, modo = this.modoPuente } = {}) {
    const b = this.bot
    let bloques = 0
    for (let intento = 0; intento < 4; intento++) {
      if (await this.ir(destino, { rango, tiempo: intento ? 10000 : 6000 })) return { ok: true, motivo: intento ? 'puente' : 'andando', bloques, modo }
      if (cancelar()) return { ok: false, motivo: 'cancelado', bloques }
      const suelo = this.sueloConectado()
      if (!suelo.length) return { ok: false, motivo: 'sin suelo', bloques }
      const dh = (c) => Math.hypot(c.x + 0.5 - destino.x, c.z + 0.5 - destino.z)
      let borde = suelo[0]
      for (const c of suelo) if (dh(c) < dh(borde) - 0.01) borde = c
      if (dh(borde) <= rango + 0.5 && Math.abs(borde.y + 1 - destino.y) < 3) return { ok: await this.ir(borde.offset(0.5, 1, 0.5), { rango: 0.8 }), motivo: 'borde', bloques }
      if (!(await this.ir(borde.offset(0.5, 1, 0.5), { rango: 0.6, tiempo: 15000 }))) return { ok: false, motivo: 'no llego al borde', bloques }
      if (cancelar()) return { ok: false, motivo: 'cancelado', bloques }
      const r = await this.puente(destino, { cancelar, maxBloques: maxBloques - bloques, rango, modo })
      bloques += r.bloques || 0
      if (!r.ok) {
        if (cancelar() || /cancelado|sin bloques|demasiado|tiempo/.test(r.motivo)) return { ...r, bloques }
        if (modo === 'god') { this.log(`El godbridge ha salido mal (${r.motivo}): sigo con puente normal.`); modo = 'seguro' } else if (intento >= 2) return { ...r, bloques }
        continue
      }
      if (destino.y > b.entity.position.y + 1.5) await this.pilar(Math.ceil(destino.y - b.entity.position.y), { cancelar })
    }
    return { ok: await this.ir(destino, { rango, tiempo: 8000 }), motivo: 'puente', bloques, modo }
  }

  // ------------------------------------------------------------ puentes ---
  /**
   * Puente hasta `destino` a la altura del bloque que pisa, en tramos rectos por los ejes (en L si va en
   * diagonal), como hace la gente. Modos:
   *  - 'god': de frente y sin agacharse, poniendo cada bloque justo cuando la mira roza el borde (godbridge).
   *  - 'rapido': de espaldas, suelta el sneak en medio del bloque y se agacha al llegar al borde.
   *  - 'seguro': de espaldas y siempre agachado.
   */
  async puente (destino, { cancelar = () => false, maxBloques = 80, rango = 1.5, tiempo = 120000, modo = this.modoPuente } = {}) {
    const b = this.bot
    const ap = this.apoyoCentro()
    if (!ap) return { ok: false, motivo: 'sin suelo', bloques: 0, modo }
    const est = { y: ap.position.y, destino, rango, cancelar, maxBloques, t0: Date.now(), tiempo, modo, puestos: 0, propios: new Set(), tick: 0, clic: -9, repetidos: new Map() }
    this.puenteando = true
    const fin = (ok, motivo) => { this.soltar(); this.puenteando = false; return { ok, motivo, bloques: est.puestos, modo } }
    try {
      let previo = null
      let rodeo = false
      for (let n = 0; n < 6; n++) {
        const p = b.entity.position
        const rx = destino.x - p.x; const rz = destino.z - p.z
        if (Math.hypot(rx, rz) <= rango) return fin(true, 'llegado')
        const d = this.ejeTramo(rx, rz, previo)
        if (!d) return fin(true, 'alineado')
        const antes = est.puestos
        const r = modo === 'god' ? await this.tramoGod(d, est) : await this.tramoEspaldas(d, est)
        // algo en medio sin haber puesto aún ningún bloque (un cofre, una pared): probar por el otro eje
        if (r === 'obstáculo' && est.puestos === antes && !rodeo && Math.abs(d.x ? rz : rx) > 0.8) { rodeo = true; previo = d; continue }
        if (r !== 'tramo') return fin(r === 'llegado' || r === 'tierra', r)
        previo = d
      }
      return fin(false, 'demasiados tramos')
    } catch (err) {
      return fin(false, err.message)
    }
  }

  /** Eje del siguiente tramo: el que más falta, sin repetir el del tramo anterior. */
  ejeTramo (rx, rz, previo) {
    const opciones = []
    if (Math.abs(rx) > 0.8) opciones.push({ d: new Vec3(Math.sign(rx), 0, 0), falta: Math.abs(rx) })
    if (Math.abs(rz) > 0.8) opciones.push({ d: new Vec3(0, 0, Math.sign(rz)), falta: Math.abs(rz) })
    opciones.sort((a, c) => c.falta - a.falta)
    const buena = opciones.find((o) => !previo || !o.d.equals(previo)) || opciones[0]
    return buena ? buena.d : null
  }

  /** Bloque que pisa justo debajo del centro (o cualquiera que pise). */
  apoyoCentro () {
    const p = this.bot.entity.position
    const bl = this.bot.blockAt(new Vec3(Math.floor(p.x), Math.floor(p.y - 0.5), Math.floor(p.z)))
    return solido(bl) ? bl : this.apoyo()
  }

  /** La fila de bloques del tramo: eje por el que avanza, eje lateral y la casilla k de la fila. */
  lineaTramo (d, y) {
    const ap = this.apoyoCentro()
    const eje = d.x ? 'x' : 'z'
    const lat = d.x ? 'z' : 'x'
    const fila = ap ? ap.position[lat] : Math.floor(this.bot.entity.position[lat])
    const sg = d.x || d.z
    return { d, y, eje, lat, fila, sg, celda: (k) => (d.x ? new Vec3(k, y, fila) : new Vec3(fila, y, k)) }
  }

  /** Bloque de la fila sobre el que está (el de debajo del centro o, si ya se asoma, el de detrás). */
  apoyoLinea (L) {
    const k = Math.floor(this.bot.entity.position[L.eje])
    for (const c of [L.celda(k), L.celda(k - L.sg)]) if (solido(this.bot.blockAt(c))) return c
    return null
  }

  /** Cuánto se asoma el centro del jugador por el borde delantero de S (positivo = ya pasado el borde). */
  asomo (L, S) {
    const borde = S[L.eje] + (L.sg > 0 ? 1 : 0)
    return (this.bot.entity.position[L.eje] - borde) * L.sg
  }

  /** Se mueve de lado (left/right según hacia dónde mire) hacia el centro de la fila. Devuelve si ya está centrado. */
  centrar (L, umbral = 0.12) {
    const b = this.bot
    const e = b.entity
    const off = e.position[L.lat] - (L.fila + 0.5)
    const der = L.lat === 'x' ? Math.cos(e.yaw) : -Math.sin(e.yaw)   // derecha = (cos yaw, -sin yaw)
    const r = off * der
    const vuelve = e.velocity[L.lat] * Math.sign(off) < -0.04          // ya va hacia el centro: no apretar más
    b.setControlState('left', r > umbral && !vuelve)
    b.setControlState('right', r < -umbral && !vuelve)
    return Math.abs(off) <= umbral
  }

  /** Frena agachado (sin caerse por el borde) hasta quedarse quieto. */
  async frenar (maxTicks = 12) {
    const b = this.bot
    for (const c of ['forward', 'back', 'left', 'right', 'sprint']) b.setControlState(c, false)
    b.setControlState('sneak', true)
    for (let t = 0; t < maxTicks; t++) {
      await b.waitForTicks(1)
      const v = b.entity.velocity
      if (Math.abs(v.x) < 0.005 && Math.abs(v.z) < 0.005) break
    }
  }

  /** Antes de un tramo: girar la cámara, centrarse en la fila (agachado) y, si hace falta, dar un paso atrás. */
  async alinear (L, yaw, pitch, { atras = false } = {}) {
    const b = this.bot
    b.setControlState('forward', false)
    for (let t = 0; t < 40; t++) {
      const falta = this.girar(yaw, pitch)
      b.setControlState('sneak', true)
      const S = this.apoyoLinea(L)
      const recular = atras && S && !solido(b.blockAt(S.plus(L.d))) && this.asomo(L, S) > -0.45
      b.setControlState('back', !!recular)
      const centrado = this.centrar(L, 0.1)
      if (falta < 2 && centrado && !recular) break
      await b.waitForTicks(1)
    }
    for (const c of ['back', 'left', 'right']) b.setControlState(c, false)
  }

  /** Comprobaciones de cada tick comunes a los dos tipos de puente. Devuelve un motivo para parar o null. */
  async comprobarTramo (est) {
    const b = this.bot
    if (est.cancelar()) return 'cancelado'
    if (Date.now() - est.t0 > est.tiempo) return 'tiempo'
    const p = b.entity.position
    if (p.y < est.y + 1 - 1.2) { this.stats.caidas++; return 'caído' }
    if (Math.hypot(est.destino.x - p.x, est.destino.z - p.z) <= est.rango) { await this.frenar(); return 'llegado' }
    if (est.puestos >= est.maxBloques) return 'demasiado largo'
    const bloque = inv.mejorBloque(b)
    if (!bloque) return 'sin bloques'
    if (!b.heldItem || !inv.esBloque(b.heldItem)) {
      b.setControlState('sneak', true)
      await inv.empunar(b, bloque)
    }
    return null
  }

  /**
   * Lo que hay delante en la fila: 'tierra' si ya pisa suelo que no ha puesto él (otra isla),
   * 'obstáculo' si hay algo a la altura del cuerpo, 'fin' si se acaba el tramo, 'hueco' si toca poner bloque.
   */
  delante (L, S, est, tc) {
    const b = this.bot
    const N = S.plus(L.d)
    const dentro = (N[L.eje] - tc) * L.sg <= 0
    if (solido(b.blockAt(N))) {
      if (est.puestos > 0 && !est.propios.has(N.toString())) return { que: 'tierra', N }
      if (!libre(b.blockAt(N.offset(0, 1, 0))) || !libre(b.blockAt(N.offset(0, 2, 0)))) return { que: 'obstáculo', N }
      return { que: dentro ? 'suelo' : 'fin', N }
    }
    return { que: dentro ? 'hueco' : 'fin', N }
  }

  /**
   * Un tramo de godbridge: mirando de frente (yaw recto, ~77° hacia abajo) y andando sin agacharse.
   * El bloque se pone en la cara delantera del bloque que pisa en el momento en que la mira roza su borde
   * de arriba (como en 1.8), así que sale un clic por bloque, a ritmo de persona. Si el bloque no está a
   * tiempo, se agacha en el borde (como haría cualquiera) y no se cae.
   */
  async tramoGod (d, est) {
    const b = this.bot
    const L = this.lineaTramo(d, est.y)
    const tc = Math.floor(est.destino[L.eje])
    const yawG = yawHacia(d.x, d.z) + azar(-0.6, 0.6) * RAD
    const pitchG = -azar(76.5, 78) * RAD
    const h = 1.62 / Math.tan(-pitchG)   // la mira cae sobre el bloque que pisa a esta distancia por delante del ojo
    await this.alinear(L, yawG, pitchG, { atras: true })
    let ultimaPos = b.entity.position.clone()
    let quieto = 0
    while (true) {
      const motivo = await this.comprobarTramo(est)
      if (motivo) return motivo
      est.tick++
      const e = b.entity
      const p = e.position
      this.girar(yawG + azar(-0.15, 0.15) * RAD, pitchG + azar(-0.15, 0.15) * RAD)
      const S = this.apoyoLinea(L)
      if (!S) { await b.waitForTicks(1); continue }   // un instante en el aire: el clutch vigila
      const o = this.asomo(L, S)
      const sig = this.delante(L, S, est, tc)
      if (sig.que === 'tierra' || sig.que === 'obstáculo') { await this.frenar(); return sig.que }
      if (sig.que === 'fin' && (S[L.eje] + 0.5 - p[L.eje]) * L.sg <= 0.3) { await this.frenar(); return 'tramo' }
      // clic cuando la mira roza el borde (±medio tick de margen), nunca dos clics seguidos en menos de 2 ticks
      if (sig.que === 'hueco' && o >= -(h + 0.1) && est.tick - est.clic >= 2) {
        const k = sig.N.toString()
        const veces = (est.repetidos.get(k) || 0) + 1
        est.repetidos.set(k, veces)
        if (veces > 3) { await this.frenar(); return 'no puedo poner bloques' }
        this.ponerRozando(S, d, est)
      }
      // piernas: de frente; si el siguiente paso le sacaría del borde sin bloque delante, agachado
      const vd = e.velocity[L.eje] * L.sg
      const peligro = !solido(b.blockAt(sig.N)) && o + vd + 0.1 > 0.2
      b.setControlState('forward', true)
      b.setControlState('sneak', peligro || !e.onGround)
      this.centrar(L, 0.12)
      if (process.env.PILOTO_DEPURAR === '1' && est.tick % 10 === 0) {
        console.log('[god]', JSON.stringify({ p: [p.x.toFixed(2), p.y.toFixed(2), p.z.toFixed(2)], S: S.toString(), o: o.toFixed(2), vd: vd.toFixed(3), que: sig.que, puestos: est.puestos, yaw: (e.yaw / RAD).toFixed(1), pitch: (e.pitch / RAD).toFixed(1) }))
      }
      if (p.distanceTo(ultimaPos) < 0.005 && !peligro) quieto++
      else quieto = 0
      ultimaPos = p.clone()
      if (quieto > 30) { await this.frenar(); return 'atascado' }
      await b.waitForTicks(1)
    }
  }

  /** Clic derecho en la cara `d` del bloque S, en su parte de arriba (donde roza la mira al hacer godbridge). */
  ponerRozando (S, d, est) {
    const b = this.bot
    const item = b.heldItem
    const N = S.plus(d)
    const delta = new Vec3(0.5 + d.x * 0.5, azar(0.88, 0.99), 0.5 + d.z * 0.5)
    est.clic = est.tick
    b._genericPlace(b.blockAt(S), d, { forceLook: 'ignore', swingArm: 'right', delta }).catch(() => {})
    // como el juego: el bloque aparece al momento en el cliente y el servidor lo confirma (o lo quita) después
    const def = item && b.registry.blocksByName[item.name]
    if (def && !b.registry.version['>=']('1.13')) b.world.setBlockStateId(N, (def.id << 4) | ((item.metadata || 0) & 15))
    else if (def) b.world.setBlockStateId(N, def.defaultState != null ? def.defaultState : def.minStateId)
    est.propios.add(N.toString())
    est.puestos++
    this.stats.bloques++
  }

  /**
   * Un tramo de espaldas (puente normal): mirando hacia atrás y abajo, recula; ya asomado al borde,
   * apunta a la cara del bloque que pisa (queda delante de la cámara, sin darse la vuelta) y lo pone.
   */
  async tramoEspaldas (d, est) {
    const b = this.bot
    const L = this.lineaTramo(d, est.y)
    const tc = Math.floor(est.destino[L.eje])
    const rapido = est.modo === 'rapido'
    const yawE = yawHacia(-d.x, -d.z) + azar(-1, 1) * RAD
    const pitchE = -azar(77.5, 80.5) * RAD
    await this.alinear(L, yawE, pitchE)
    let pendiente = null
    let fallos = 0
    let ultimaPos = b.entity.position.clone()
    let quieto = 0
    while (true) {
      const motivo = await this.comprobarTramo(est)
      if (motivo) return motivo
      est.tick++
      const e = b.entity
      const p = e.position
      const S = this.apoyoLinea(L)
      if (!S) { this.girar(yawE, pitchE); await b.waitForTicks(1); continue }
      const o = this.asomo(L, S)
      const sig = this.delante(L, S, est, tc)
      if (sig.que === 'tierra' || sig.que === 'obstáculo') { await this.frenar(); return sig.que }
      const vd = e.velocity[L.eje] * L.sg
      const agachado = !rapido || (sig.que !== 'suelo' && o + vd + 0.1 > -0.35) || !e.onGround
      if (sig.que === 'fin' && (S[L.eje] + 0.5 - p[L.eje]) * L.sg <= (agachado ? 0.1 : 0.3)) { await this.frenar(); return 'tramo' }

      // cámara: de espaldas y abajo; ya asomado (centro pasado el borde), a la cara del bloque que pisa
      const asomado = sig.que === 'hueco' && o > 0.08
      let listo = false
      if (asomado) {
        const borde = S[L.eje] + (L.sg > 0 ? 1 : 0)
        const cara = L.celda(0)
        cara[L.eje] = borde
        cara[L.lat] = L.fila + 0.5
        cara.y = est.y + 0.5 + azar(-0.15, 0.15)
        const a = this.angulosA(cara)
        listo = this.girar(a.yaw, a.pitch) < 6
      } else this.girar(yawE, pitchE)

      // piernas: hacia atrás, agachado al llegar al borde (o siempre en el modo seguro)
      b.setControlState('back', true)
      b.setControlState('sneak', agachado)
      this.centrar(L, 0.15)

      if (asomado && listo && !pendiente) {
        const cur = b.blockAtCursor(ALCANCE_BLOQUE)
        const ok = cur && cur.position.equals(S) && cur.face === caraNumero(d)
        if (ok || fallos >= 2) {   // si la mira no cuadra tras dos intentos, se pone igual en esa cara
          const delta = ok && cur.intersect ? cur.intersect.minus(S) : undefined
          est.clic = est.tick
          est.propios.add(sig.N.toString())   // antes de que llegue la respuesta: no confundirlo con otra isla
          pendiente = b._placeBlockWithOptions(b.blockAt(S), d, { forceLook: 'ignore', swingArm: 'right', delta })
            .then(() => { est.puestos++; this.stats.bloques++; fallos = 0 })
            .catch(() => { fallos++ })
            .finally(() => { pendiente = null })
        } else fallos += 0.25
      }
      if (process.env.PILOTO_DEPURAR === '1' && est.tick % 20 === 0) {
        console.log('[puente]', JSON.stringify({ p: [p.x.toFixed(2), p.y.toFixed(2), p.z.toFixed(2)], S: S.toString(), o: o.toFixed(2), que: sig.que, asomado, listo, fallos, yaw: (e.yaw / RAD).toFixed(0), pitch: (e.pitch / RAD).toFixed(0) }))
      }
      if (fallos >= 6) return 'no puedo poner bloques'
      if (p.distanceTo(ultimaPos) < 0.005 && !pendiente && !asomado) quieto++
      else quieto = 0
      ultimaPos = p.clone()
      if (quieto > 40) { await this.frenar(); return 'atascado' }
      await b.waitForTicks(1)
    }
  }

  // ------------------------------------------------------------ pilar ---
  /** Subir `n` bloques poniendo bloques debajo al saltar. */
  async pilar (n, { cancelar = () => false } = {}) {
    const b = this.bot
    let subidos = 0
    for (let i = 0; i < n * 3 && subidos < n; i++) {
      if (cancelar()) break
      const bloque = inv.mejorBloque(b)
      if (!bloque) break
      await inv.empunar(b, bloque)
      if (!libre(b.blockAt(b.entity.position.offset(0, 2.2, 0)))) break   // techo
      const ap = this.apoyo()
      if (!ap) break
      await this.mirar(ap.position.offset(0.5, 1, 0.5), { tolerancia: 8 })
      b.setControlState('jump', true)
      let puesto = false
      for (let t = 0; t < 14; t++) {
        await b.waitForTicks(1)
        this.girar(b.entity.yaw, -89.5 * RAD)
        if (b.entity.position.y > ap.position.y + 2.05) {
          b.setControlState('jump', false)
          try {
            await b._placeBlockWithOptions(ap, new Vec3(0, 1, 0), { forceLook: 'ignore', swingArm: 'right' })
            puesto = true
            this.stats.bloques++
          } catch (e) {}
          break
        }
      }
      b.setControlState('jump', false)
      if (puesto) subidos++
      await b.waitForTicks(azar(2, 5) | 0)
    }
    return subidos
  }

  // ------------------------------------------------------------ ayudas para combate ---
  /** ¿Es seguro moverse en la dirección (dx, dz) unos `paso` bloques desde donde está? */
  seguroHacia (dx, dz, paso = 0.9) {
    const p = this.bot.entity.position
    const n = Math.hypot(dx, dz) || 1
    return this.pisable(new Vec3(p.x + dx / n * paso, p.y, p.z + dz / n * paso), 3)
  }

  /** ¿Delante (dirección fwd) hay un escalón de un bloque que se sube saltando (y sitio para la cabeza)? */
  escalonDelante (fwd, paso = 0.6) {
    const p = this.bot.entity.position
    const n = Math.hypot(fwd.x, fwd.z) || 1
    const x = Math.floor(p.x + fwd.x / n * paso); const z = Math.floor(p.z + fwd.z / n * paso); const y = Math.floor(p.y + 0.01)
    const libre = (b) => b && !solido(b) && !peligroso(b)
    return solido(this.bot.blockAt(new Vec3(x, y, z))) && libre(this.bot.blockAt(new Vec3(x, y + 1, z))) &&
      libre(this.bot.blockAt(new Vec3(x, y + 2, z))) && libre(this.bot.blockAt(new Vec3(Math.floor(p.x), y + 2, Math.floor(p.z))))
  }

  /** Dirección (x, z) hacia el interior del suelo (lejos del vacío) o null si está todo firme alrededor. */
  haciaDentro () {
    const p = this.bot.entity.position
    let sx = 0; let sz = 0; let vacio = 0
    for (let a = 0; a < 8; a++) {
      const dx = Math.cos(a * Math.PI / 4); const dz = Math.sin(a * Math.PI / 4)
      if (!this.pisable(new Vec3(p.x + dx * 1.6, p.y, p.z + dz * 1.6), 3)) { sx -= dx; sz -= dz; vacio++ }
    }
    if (!vacio) return null
    return { x: sx, z: sz, vacio }
  }
}

function caraNumero (d) {   // caras de prismarine: 0 abajo, 1 arriba, 2 norte(-z), 3 sur(+z), 4 oeste(-x), 5 este(+x)
  if (d.y < 0) return 0
  if (d.y > 0) return 1
  if (d.z < 0) return 2
  if (d.z > 0) return 3
  if (d.x < 0) return 4
  return 5
}

module.exports = { Movimiento, solido, libre, difAngulo, yawHacia, RAD }
