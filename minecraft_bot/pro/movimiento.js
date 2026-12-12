'use strict'
/*
 * Movimiento del modo Jugador: andar sin caerse al vacío, hacer puentes (agachado, como una persona),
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
    this.rapido = !!opciones.rapido        // puentes más rápidos (suelta el sneak en el centro del bloque)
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
   * Llegar a un sitio aunque haya vacío en medio: anda hasta el borde más cercano y hace puente.
   * Devuelve { ok, motivo }.
   */
  async llegar (destino, { rango = 2, cancelar = () => false, maxBloques = 80 } = {}) {
    const b = this.bot
    if (await this.ir(destino, { rango, tiempo: 6000 })) return { ok: true, motivo: 'andando' }
    if (cancelar()) return { ok: false, motivo: 'cancelado' }
    const suelo = this.sueloConectado()
    if (!suelo.length) return { ok: false, motivo: 'sin suelo' }
    const dh = (c) => Math.hypot(c.x + 0.5 - destino.x, c.z + 0.5 - destino.z)
    let borde = suelo[0]
    for (const c of suelo) if (dh(c) < dh(borde) - 0.01) borde = c
    if (dh(borde) <= rango + 0.5 && Math.abs(borde.y + 1 - destino.y) < 3) return { ok: await this.ir(borde.offset(0.5, 1, 0.5), { rango: 0.8 }), motivo: 'borde' }
    if (!(await this.ir(borde.offset(0.5, 1, 0.5), { rango: 0.6, tiempo: 15000 }))) return { ok: false, motivo: 'no llego al borde' }
    if (cancelar()) return { ok: false, motivo: 'cancelado' }
    const r = await this.puente(destino, { cancelar, maxBloques, rango })
    if (!r.ok) return r
    if (destino.y > b.entity.position.y + 1.5) await this.pilar(Math.ceil(destino.y - b.entity.position.y), { cancelar })
    await this.ir(destino, { rango, tiempo: 8000 })
    return { ok: true, motivo: 'puente' }
  }

  // ------------------------------------------------------------ puentes ---
  /**
   * Puente hacia `destino` a la altura del bloque que pisa: de espaldas, agachado al llegar al borde,
   * mirando a la cara del bloque antes de ponerlo. Sirve en recto y en diagonal (escalera de bloques).
   */
  async puente (destino, { cancelar = () => false, maxBloques = 80, rango = 1.5, tiempo = 120000 } = {}) {
    const b = this.bot
    const ap = this.apoyo()
    if (!ap) return { ok: false, motivo: 'sin suelo' }
    const y = ap.position.y
    const inicio = b.entity.position.clone()
    const dir = new Vec3(destino.x - inicio.x, 0, destino.z - inicio.z)
    if (dir.norm() < 0.5) return { ok: true, motivo: 'ya estoy' }
    const u = dir.normalize()
    const yawEspaldas = yawHacia(-u.x, -u.z)
    const pitchPuente = azar(77.5, 80.5) * RAD
    this.puenteando = true
    let puestos = 0
    let fallos = 0
    let pendiente = null
    let quieto = 0
    let ultimaPos = b.entity.position.clone()
    const t0 = Date.now()
    const fin = (ok, motivo) => { this.soltar(); this.puenteando = false; return { ok, motivo, bloques: puestos } }
    try {
      while (true) {
        if (cancelar()) return fin(false, 'cancelado')
        if (Date.now() - t0 > tiempo) return fin(false, 'tiempo')
        const e = b.entity
        const p = e.position
        if (p.y < y + 1 - 1.2) { this.stats.caidas++; return fin(false, 'caído') }
        const restante = Math.hypot(destino.x - p.x, destino.z - p.z)
        if (restante <= rango) return fin(true, 'llegado')
        if (puestos >= maxBloques) return fin(false, 'demasiado largo')
        const bloque = inv.mejorBloque(b)
        if (!bloque) return fin(false, 'sin bloques')
        if (!b.heldItem || !inv.esBloque(b.heldItem)) await inv.empunar(b, bloque)

        // dónde estoy y qué casilla toca poner
        const s = this.apoyo() || b.blockAt(new Vec3(Math.floor(p.x), y, Math.floor(p.z)))
        const S = s ? s.position : new Vec3(Math.floor(p.x), y, Math.floor(p.z))
        const sig = this.siguienteCasilla(S, y, inicio, u, destino)

        // cámara: de espaldas al destino y mirando abajo; ya asomado al borde, a la cara del bloque
        // (asomado, la cara queda detrás y debajo de los pies: se ve sin darse la vuelta)
        let listo = false
        const asomado = sig && this.asomado(p, S, sig.d)
        if (sig && asomado && !solido(b.blockAt(sig.c))) {
          const cara = S.offset(0.5 + sig.d.x * 0.5, 0.5 + azar(-0.15, 0.15), 0.5 + sig.d.z * 0.5)
          const a = this.angulosA(cara)
          const falta = this.girar(a.yaw, a.pitch)
          listo = falta < 6
        } else {
          this.girar(yawEspaldas, pitchPuente)
        }

        // piernas: hacia atrás; agachado cerca del borde (o siempre si no va en modo rápido)
        const enBorde = this.cercaDeVacio(p, S, 0.6)
        b.setControlState('back', true)
        b.setControlState('sneak', !this.rapido || enBorde || !e.onGround)
        // corregir la deriva lateral para no salirse de la línea
        const lado = this.desvio(p, inicio, u)
        b.setControlState('left', false)
        b.setControlState('right', false)
        if (Math.abs(lado) > 0.35 && !enBorde) b.setControlState(lado > 0 ? 'left' : 'right', true)

        // poner el bloque cuando está asomado al borde y la mira está en la cara
        if (sig && !pendiente && listo && asomado && !solido(b.blockAt(sig.c))) {
          const cur = b.blockAtCursor(ALCANCE_BLOQUE)
          const ref = b.blockAt(S)
          const ok = cur && cur.position.equals(S) && cur.face === caraNumero(sig.d)
          if (ok || fallos >= 2) {   // si la mira no cuadra tras dos intentos, se pone igual en esa cara
            const delta = ok && cur.intersect ? cur.intersect.minus(S) : undefined
            pendiente = b._placeBlockWithOptions(ref, sig.d, { forceLook: 'ignore', swingArm: 'right', delta })
              .then(() => { puestos++; this.stats.bloques++; fallos = 0 })
              .catch(() => { fallos++ })
              .finally(() => { pendiente = null })
          } else fallos += 0.25
        }
        if (fallos >= 6) return fin(false, 'no puedo poner bloques')

        // atascado (algo en medio): salta una vez
        if (p.distanceTo(ultimaPos) < 0.01 && !pendiente && !asomado) quieto++
        else quieto = 0
        ultimaPos = p.clone()
        if (quieto > 40) return fin(false, 'atascado')
        await b.waitForTicks(1)
      }
    } catch (err) {
      return fin(false, err.message)
    }
  }

  /** Casilla siguiente del puente desde S: la vecina (en cruz) que acerca al destino sin alejarse de la línea. */
  siguienteCasilla (S, y, inicio, u, destino) {
    const sx = Math.sign(u.x); const sz = Math.sign(u.z)
    const cands = []
    if (Math.abs(u.x) > 0.15) cands.push(new Vec3(sx, 0, 0))
    if (Math.abs(u.z) > 0.15) cands.push(new Vec3(0, 0, sz))
    let mejor = null
    for (const d of cands) {
      const c = new Vec3(S.x + d.x, y, S.z + d.z)
      const cx = c.x + 0.5; const cz = c.z + 0.5
      const lado = Math.abs((cx - inicio.x) * u.z - (cz - inicio.z) * u.x)
      const dist = Math.hypot(destino.x - cx, destino.z - cz)
      const puntos = lado * 1.3 + dist
      if (!mejor || puntos < mejor.puntos) mejor = { c, d, puntos }
    }
    return mejor
  }

  /** Distancia lateral a la línea del puente (positivo = a la izquierda mirando de espaldas). */
  desvio (p, inicio, u) { return (p.x - inicio.x) * u.z - (p.z - inicio.z) * u.x }

  /** ¿Está a menos de `margen` de algún borde de S que dé al vacío? (para agacharse a tiempo) */
  cercaDeVacio (p, S, margen) {
    for (const d of [new Vec3(1, 0, 0), new Vec3(-1, 0, 0), new Vec3(0, 0, 1), new Vec3(0, 0, -1)]) {
      if (solido(this.bot.blockAt(S.plus(d)))) continue
      if (this.cercaDelBorde(p, S, d, margen)) return true
    }
    return false
  }

  cercaDelBorde (p, S, d, margen) {
    const borde = d.x ? (d.x > 0 ? S.x + 1 : S.x) : (d.z > 0 ? S.z + 1 : S.z)
    const v = d.x ? p.x : p.z
    return Math.abs(borde - v) < margen || (d.x ? (d.x > 0 ? v > borde : v < borde) : (d.z > 0 ? v > borde : v < borde))
  }

  asomado (p, S, d) {
    const borde = d.x ? (d.x > 0 ? S.x + 1 : S.x) : (d.z > 0 ? S.z + 1 : S.z)
    const v = d.x ? p.x : p.z
    const sgn = d.x || d.z
    return (v - borde) * sgn > -0.08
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
        this.girar(b.entity.yaw, 89.5 * RAD)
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
