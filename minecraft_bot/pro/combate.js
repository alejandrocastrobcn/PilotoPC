'use strict'
/*
 * Combate del modo Jugador (PvP de 1.8 y de 1.9+), con límites humanos:
 *  - solo ataca a jugadores reales que ve (nada de invisibles, NPC o gente fuera de la lista de jugadores);
 *  - alcance 3 bloques como mucho, 7–11 clics por segundo con variación, cámara con giro limitado;
 *  - nunca da un paso hacia el vacío para pegar; si le empujan, vuelve hacia dentro.
 * Trucos de jugador normal: W-tap (reiniciar el sprint para empujar más), strafe, saltos para críticos,
 * arco con caída de la flecha, bolas de nieve/huevos para empujar y manzana de oro con poca vida.
 */
const { Vec3 } = require('vec3')
const { goals } = require('mineflayer-pathfinder')
const inv = require('./inventario')
const { texto, azar, esperar } = require('./util')
const { yawHacia, RAD } = require('./movimiento')

const ALCANCE = 3.0
const VELOCIDAD_ATAQUE = {   // 1.9+: ataques por segundo de cada arma
  sword: 1.6, _axe: 0.9, wooden_axe: 0.8, stone_axe: 0.8, iron_axe: 0.9, golden_axe: 1.0, diamond_axe: 1.0, netherite_axe: 1.0,
  pickaxe: 1.2, shovel: 1.0, hoe: 1.0, mano: 4.0
}
const ESTILOS = {
  agresivo: { cps: [8.5, 11], perseguir: 28, huirVida: 3, manzanaVida: 9, saltos: 0.22, wtap: 0.9 },
  equilibrado: { cps: [7.5, 10.5], perseguir: 18, huirVida: 5, manzanaVida: 11, saltos: 0.14, wtap: 0.75 },
  defensivo: { cps: [7, 10], perseguir: 10, huirVida: 7, manzanaVida: 13, saltos: 0.08, wtap: 0.6 }
}

function cajaDe (ent) {
  const w = (ent.width || 0.6) / 2 + 0.1   // en 1.8 la caja de golpe es 0.1 más grande
  const h = (ent.height || 1.8) + 0.1
  const p = ent.position
  return { min: new Vec3(p.x - w, p.y - 0.1, p.z - w), max: new Vec3(p.x + w, p.y + h, p.z + w) }
}

/** Distancia del rayo (origen, dir unitaria) a la caja, o null si no la toca. */
function rayoCaja (o, d, caja) {
  let tmin = 0; let tmax = Infinity
  for (const k of ['x', 'y', 'z']) {
    if (Math.abs(d[k]) < 1e-9) {
      if (o[k] < caja.min[k] || o[k] > caja.max[k]) return null
    } else {
      let t1 = (caja.min[k] - o[k]) / d[k]
      let t2 = (caja.max[k] - o[k]) / d[k]
      if (t1 > t2) [t1, t2] = [t2, t1]
      tmin = Math.max(tmin, t1)
      tmax = Math.min(tmax, t2)
      if (tmin > tmax) return null
    }
  }
  return tmin
}

function vistaDir (yaw, pitch) {
  return new Vec3(-Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch))
}

const transparente = (b) => /glass|pane|leaves|ice|fence|bars|slime|barrier/.test(b.name)

class Combate {
  constructor (bot, { mov, det, cfg = {}, log = () => {} } = {}) {
    this.bot = bot
    this.mov = mov
    this.det = det
    this.cfg = cfg
    this.log = log
    this.v19 = (() => { try { return bot.registry.version['>=']('1.9') } catch (e) { return false } })()
    this.estilo('equilibrado')
    this.objetivo = null
    this.comiendo = false
    this.ultimoGolpe = 0
    this.ultimoAtaque = 0
    this.agresor = null
    this.historial = new Map()   // id -> posiciones recientes (para calcular su velocidad)
    this.inalcanzables = new Map()   // id -> hasta cuándo no perseguirle (está al otro lado del vacío)
    this.stats = { golpes: 0, aciertos: 0, recibidos: 0, peleas: 0, ganadas: 0, flechas: 0, manzanas: 0 }
    this._tick = () => this.registrar()
    this._dano = (ent) => this.alDano(ent)
    bot.on('physicsTick', this._tick)
    bot.on('entityHurt', this._dano)
  }

  cerrar () {
    this.bot.removeListener('physicsTick', this._tick)
    this.bot.removeListener('entityHurt', this._dano)
  }

  estilo (nombre) {
    this.nombreEstilo = ESTILOS[nombre] ? nombre : 'equilibrado'
    this.e = ESTILOS[this.nombreEstilo]
  }

  // --------------------------------------------------------- quién es quién ---
  registrar () {
    const ahora = Date.now()
    for (const ent of Object.values(this.bot.entities)) {
      if (ent.type !== 'player' || ent === this.bot.entity) continue
      let h = this.historial.get(ent.id)
      if (!h) { h = []; this.historial.set(ent.id, h) }
      h.push({ t: ahora, p: ent.position.clone() })
      if (h.length > 10) h.shift()
    }
    if (this.historial.size > 80) for (const id of this.historial.keys()) if (!this.bot.entities[id]) this.historial.delete(id)
  }

  /** Velocidad estimada (bloques/tick) de una entidad a partir de sus últimas posiciones. */
  velocidad (ent) {
    const h = this.historial.get(ent.id)
    if (!h || h.length < 3) return new Vec3(0, 0, 0)
    const a = h[Math.max(0, h.length - 5)]; const b = h[h.length - 1]
    const ticks = Math.max(1, (b.t - a.t) / 50)
    return b.p.minus(a.p).scaled(1 / ticks)
  }

  invisible (ent) {
    const f = ent.metadata && ent.metadata[0]
    return typeof f === 'number' && (f & 0x20) !== 0
  }

  /** Jugador real: está en la lista de jugadores, no es espectador ni invisible y su nombre no es de NPC. */
  esJugadorReal (ent) {
    if (!ent || ent.type !== 'player' || ent === this.bot.entity || !ent.username) return false
    const j = this.bot.players[ent.username]
    if (!j || !j.entity || j.entity.id !== ent.id) return false
    if (j.gamemode === 3) return false
    if (this.invisible(ent)) return false
    if (/§|^\W|npc|^cit-|^\[|shop|tienda/i.test(ent.username)) return false
    return true
  }

  esAliado (ent) {
    const bot = this.bot
    const nombre = ent.username
    if (!nombre) return false
    const dueno = String(this.cfg.dueno || '').toLowerCase()
    if (dueno && nombre.toLowerCase() === dueno) return true   // nunca pegar al dueño
    if (this.cfg.modalidad === 'solo') return false
    const mio = bot.teamMap && bot.teamMap[bot.username]
    const suyo = bot.teamMap && bot.teamMap[nombre]
    if (mio && suyo) {
      const pm = texto(mio.prefix); const ps = texto(suyo.prefix)
      const cm = String(mio.prefix || '').match(/§[0-9a-f]/); const cs = String(suyo.prefix || '').match(/§[0-9a-f]/)
      if (mio === suyo) return !this.equipoGigante(mio)
      if (cm && cs) return cm[0] === cs[0] && pm === ps
    }
    // armadura de cuero del mismo color (Bedwars)
    const color = (it) => it && it.nbt && it.nbt.value && it.nbt.value.display && it.nbt.value.display.value.color && it.nbt.value.display.value.color.value
    const miColor = color(bot.inventory.slots[6]) || color(bot.inventory.slots[5])
    if (miColor && ent.equipment) {
      for (const it of ent.equipment.slice(1)) if (color(it) === miColor) return true
    }
    return false
  }

  /** Algunos servidores meten a todos en el mismo «equipo» del marcador: entonces no sirve para saber aliados. */
  equipoGigante (equipo) {
    const n = equipo && equipo.membersMap ? Object.keys(equipo.membersMap).length : 0
    const max = { dobles: 2, trios: 3, cuartetos: 4 }[this.cfg.modalidad] || 4
    return n > max
  }

  enemigos (rango = 32) {
    const yo = this.bot.entity
    if (!yo) return []
    return Object.values(this.bot.entities)
      .filter((ent) => this.esJugadorReal(ent) && !this.esAliado(ent) && ent.position.distanceTo(yo.position) <= rango)
      .sort((a, b) => a.position.distanceTo(yo.position) - b.position.distanceTo(yo.position))
  }

  // --------------------------------------------------------- vista y alcance ---
  ojo () { const e = this.bot.entity; return e.position.offset(0, e.eyeHeight || 1.62, 0) }

  /** Distancia del ojo al punto más cercano de su caja. */
  distancia (ent) {
    const o = this.ojo(); const c = cajaDe(ent)
    const cx = Math.max(c.min.x, Math.min(o.x, c.max.x))
    const cy = Math.max(c.min.y, Math.min(o.y, c.max.y))
    const cz = Math.max(c.min.z, Math.min(o.z, c.max.z))
    return o.distanceTo(new Vec3(cx, cy, cz))
  }

  /** ¿Hay línea de visión (a la cabeza o al pecho)? Con `fisico`, el cristal también tapa. */
  veo (ent, fisico = false) {
    const o = this.ojo()
    for (const h of [1.6, 1.0, 0.3]) {
      const p = ent.position.offset(0, h, 0)
      const d = p.minus(o)
      const dist = d.norm()
      if (dist < 0.5) return true
      const golpe = this.bot.world.raycast(o, d.normalize(), dist, (b) => b.boundingBox === 'block' && (fisico || !transparente(b)))
      if (!golpe) return true
    }
    return false
  }

  /** ¿La mira está encima de él y a menos de 3 bloques, sin nada en medio? */
  apuntado (ent) {
    const e = this.bot.entity
    const d = vistaDir(e.yaw, e.pitch)
    const t = rayoCaja(this.ojo(), d, cajaDe(ent))
    if (t === null || t > ALCANCE) return false
    const golpe = this.bot.world.raycast(this.ojo(), d, t, (b) => b.boundingBox === 'block')
    return !golpe
  }

  puntoDeMira (ent, adelanto = 2) {
    const v = this.velocidad(ent)
    const alto = this.cfg.altoMira || 1.25
    if (this.ruido === undefined || Math.random() < 0.08) this.ruido = new Vec3(azar(-0.12, 0.12), azar(-0.18, 0.18), azar(-0.12, 0.12))
    return ent.position.offset(v.x * adelanto, alto, v.z * adelanto).plus(this.ruido)
  }

  // --------------------------------------------------------- golpes recibidos ---
  alDano (ent) {
    if (ent === this.bot.entity) {
      this.stats.recibidos++
      // quién ha sido: el enemigo más cercano que me mira (o el que tengo delante)
      let mejor = null; let md = 6
      for (const en of this.enemigos(6)) {
        const d = en.position.distanceTo(ent.position)
        if (d < md) { md = d; mejor = en }
      }
      if (mejor) { this.agresor = mejor; this.tAgresor = Date.now() }
      this.bot.emit('pro:golpeado', mejor)
    } else if (this.objetivo && ent.id === this.objetivo.id && Date.now() - this.ultimoAtaque < 400) {
      this.stats.aciertos++
    }
  }

  ultimoAgresor (ms = 4000) {
    if (!this.agresor || Date.now() - this.tAgresor > ms) return null
    return this.bot.entities[this.agresor.id] ? this.agresor : null
  }

  /** El que hay que atender ya: el que me pega o el enemigo visible más cercano a menos de `rango`. */
  amenaza (rango = 6) {
    const a = this.ultimoAgresor()
    if (a && this.esJugadorReal(a) && this.distancia(a) < rango + 2 && this.alcanzable(a)) return a
    for (const en of this.enemigos(rango)) if (this.veo(en) && this.alcanzable(en)) return en
    return null
  }

  /** ¿Merece la pena ir a por él? No si hace poco no había camino hasta él (salvo que ya esté encima). */
  alcanzable (ent) {
    const hasta = this.inalcanzables.get(ent.id)
    if (!hasta || Date.now() > hasta) { this.inalcanzables.delete(ent.id); return true }
    return this.distancia(ent) < 3.6
  }

  // --------------------------------------------------------- pelear ---
  cps () { return azar(this.e.cps[0], this.e.cps[1]) }

  enfriamiento () {
    if (!this.v19) return 0
    const n = this.bot.heldItem ? this.bot.heldItem.name : 'mano'
    let v = VELOCIDAD_ATAQUE.mano
    for (const [k, s] of Object.entries(VELOCIDAD_ATAQUE)) if (n === k || n.endsWith(k) || n.endsWith('_' + k)) v = s
    return 1000 / v
  }

  async prepararArma () {
    const arma = inv.mejorArma(this.bot)
    if (arma) await inv.empunar(this.bot, arma)
  }

  /**
   * Pelea con `obj` hasta que muera, se escape, o `cancelar()` diga basta.
   * Devuelve 'muerto' | 'desaparecido' | 'lejos' | 'inalcanzable' | 'huyo' | 'cancelado' | 'tiempo' | 'me muero'.
   */
  async pelear (obj, { cancelar = () => false, maxMs = 45000, perseguir, sinHuir = false } = {}) {
    const b = this.bot
    const mov = this.mov
    this.objetivo = obj
    this.stats.peleas++
    perseguir = perseguir || this.e.perseguir
    await this.prepararArma()
    let siguienteClic = Date.now() + azar(60, 160)
    let wtap = 0
    let lado = Math.random() < 0.5 ? 'left' : 'right'
    let cambioLado = Date.now() + azar(400, 1200)
    let siguiendo = false
    let sinCamino = 0
    let rodearHasta = 0           // una vez rodeando, seguir un rato (si no, va y viene entre recto y rodear)
    let atasco = null             // yendo recto empujando hacia delante: ¿me muevo de verdad?
    let ultimaVidaBaja = 0
    const t0 = Date.now()
    const cuenta = { ticks: 0, veo: 0, alcanzo: 0, mirandole: 0, siguiendo: 0, clics: 0 }
    const fin = (r) => {
      if (r === 'tiempo' && process.env.PILOTO_DEPURAR && process.env.PILOTO_DEPURAR !== '0') {   // solo en pruebas
        const yo = b.entity && b.entity.position
        this.log('DIAG pelea por tiempo: ' + JSON.stringify({ cuenta, yo: yo && yo.floored().toString(), el: obj.position.floored().toString(), d: this.distancia(obj).toFixed(1),
          firme: yo ? this.lineaFirme(yo, obj.position) : null, vida: b.health }))
      }
      mov.soltar()
      if (siguiendo) b.pathfinder.setGoal(null)
      this.objetivo = null
      if (r === 'muerto') this.stats.ganadas++
      if (r === 'inalcanzable') this.inalcanzables.set(obj.id, Date.now() + 15000)
      return r
    }
    try {
      while (true) {
        if (cancelar()) return fin('cancelado')
        if (Date.now() - t0 > maxMs) return fin('tiempo')
        if (!b.entity || b.health <= 0) return fin('me muero')
        if (!b.entities[obj.id] || !obj.isValid) return fin(this.cercaDeMorir(obj) ? 'muerto' : 'desaparecido')
        if (!this.esJugadorReal(obj)) return fin('muerto')
        const d = this.distancia(obj)
        if (d > perseguir) return fin('lejos')
        const veo = this.veo(obj)
        const alcanzo = veo && this.veo(obj, true)

        // ¿huir? con muy poca vida y sin manzanas, se aparta hacia dentro de la isla
        if (b.health <= this.e.huirVida && !inv.buscar(b, /golden_apple/) && d < 5) {
          if (Date.now() - ultimaVidaBaja > 2500) { ultimaVidaBaja = Date.now(); this.log('Poca vida: me aparto.') }
          if (this.cfg.huir !== false && !sinHuir) return fin('huyo')
        }
        // manzana de oro con poca vida (sin dejar de moverse)
        if (!this.comiendo && b.health <= this.e.manzanaVida && inv.buscar(b, /golden_apple/) && (d > 2.5 || b.health <= 6)) this.comer()

        // la mira que ya conoce el servidor (la del tick anterior) es la que vale para pegar
        const mirandole = alcanzo && d <= ALCANCE && this.apuntado(obj)
        cuenta.ticks++; if (veo) cuenta.veo++; if (alcanzo) cuenta.alcanzo++; if (mirandole) cuenta.mirandole++; if (siguiendo) cuenta.siguiendo++
        // cámara
        const punto = this.puntoDeMira(obj, d < 3 ? 1 : 2)
        const a = mov.angulosA(punto)
        mov.girar(a.yaw, a.pitch, this.giroCombate(d))

        // piernas
        const yo = b.entity.position
        const rectoVacio = !this.lineaFirme(yo, obj.position)
        // el paso directo hacia él pisa vacío (él en el puente y yo en la isla, o al revés): rodear por donde se pueda
        const pasoMalo = !mov.seguroHacia(obj.position.x - yo.x, obj.position.z - yo.z)
        // yendo recto 1,2 s sin moverme apenas (algo en medio que no se salta): rodear
        const empujo = !siguiendo && d > ALCANCE && b.getControlState('forward')
        if (!empujo || !atasco || yo.distanceTo(atasco.p) > 0.6) atasco = empujo ? { t: Date.now(), p: yo.clone() } : null
        else if (Date.now() - atasco.t > 1200) { rodearHasta = Date.now() + 2500; atasco = null }
        if (((!veo || rectoVacio) && d > 3.2) || (pasoMalo && d > ALCANCE - 0.3) || (Date.now() < rodearHasta && d > ALCANCE)) {
          // rodear por suelo firme con el buscador de caminos
          if (!siguiendo) { b.pathfinder.setGoal(new goals.GoalFollow(obj, 1.6), true); siguiendo = true; rodearHasta = Math.max(rodearHasta, Date.now() + 1200) }
          if (!b.pathfinder.isMoving()) sinCamino++
          else sinCamino = 0
          if (sinCamino > 30) return fin('inalcanzable')
        } else {
          if (siguiendo) { b.pathfinder.setGoal(null); siguiendo = false; sinCamino = 0 }
          this.piernas(obj, d, { wtap: wtap > 0, lado })
          if (b.getControlState('forward')) cuenta.adelante = (cuenta.adelante || 0) + 1
        }
        if (wtap > 0) wtap--
        if (Date.now() > cambioLado) {
          lado = Math.random() < 0.15 ? null : (lado === 'left' ? 'right' : 'left')
          cambioLado = Date.now() + azar(350, 1300)
        }

        // brazo
        const ahora = Date.now()
        if (!this.comiendo && ahora >= siguienteClic) {
          siguienteClic = ahora + Math.max(75, 1000 / this.cps() + azar(-20, 20))   // nunca más rápido que una persona
          const listo = !this.v19 || ahora - this.ultimoAtaque >= this.enfriamiento() * azar(0.92, 1.05)
          if (mirandole && listo) {
            if (!b.heldItem || inv.valorArma(b.heldItem) < inv.valorArma(inv.mejorArma(b))) await this.prepararArma()
            b.attack(obj)
            this.ultimoAtaque = ahora
            this.stats.golpes++
            if (Math.random() < this.e.wtap) wtap = Math.round(azar(1, 3))
            if (this.v19) siguienteClic = ahora + this.enfriamiento() * azar(0.95, 1.1)
          } else if (d < 4.2 && veo && !this.v19 && Math.random() < 0.6) {
            b.swingArm()   // un clic al aire, como cualquiera
          }
        }
        await b.waitForTicks(1)
      }
    } catch (e) {
      this.log('Fallo en la pelea:', e.message)
      if (/Timeout waiting/.test(e.message)) {
        const b = this.bot; const p = b.entity && b.entity.position
        this.log('DIAG', JSON.stringify({ pos: p && p.floored(), col: p ? !!b.world.getColumnAt(p) : null, bloque: p && b.blockAt(p) ? b.blockAt(p).name : null,
          vida: b.health, vivo: b.isAlive, modo: b.game && b.game.gameMode, fisica: b.physicsEnabled, montado: !!b.vehicle }))
      }
      return fin('error')
    }
  }

  cercaDeMorir (obj) { return this.stats.aciertos > 0 && Date.now() - this.ultimoAtaque < 1500 }

  giroCombate (d) { return d < 4 ? 32 : 22 }

  /** Controles de movimiento en la pelea, sin pisar nunca el vacío. */
  piernas (obj, d, { wtap, lado }) {
    const b = this.bot
    const mov = this.mov
    const yaw = b.entity.yaw
    const fwd = { x: -Math.sin(yaw), z: -Math.cos(yaw) }
    const der = { x: Math.cos(yaw), z: -Math.sin(yaw) }
    // si estoy al borde, primero hacia dentro
    const dentro = mov.haciaDentro()
    let adelante = d > 2.4 && !wtap
    let atras = false
    if (d < 1.2) { adelante = false; atras = true }
    if (adelante && !mov.seguroHacia(fwd.x, fwd.z)) adelante = false
    if (atras && !mov.seguroHacia(-fwd.x, -fwd.z)) atras = false
    let izq = lado === 'left'; let dch = lado === 'right'
    if (izq && !mov.seguroHacia(-der.x, -der.z)) { izq = false; dch = mov.seguroHacia(der.x, der.z) }
    if (dch && !mov.seguroHacia(der.x, der.z)) { dch = false; izq = mov.seguroHacia(-der.x, -der.z) }
    if (dentro && dentro.vacio >= 3) {
      // empujado al borde: el paso que más me aleja del vacío
      const pf = fwd.x * dentro.x + fwd.z * dentro.z
      const pd = der.x * dentro.x + der.z * dentro.z
      if (pf > 0.3) adelante = adelante || d > 1.5
      if (pf < -0.3) { adelante = false; atras = mov.seguroHacia(-fwd.x, -fwd.z) }
      if (Math.abs(pd) > 0.3) { dch = pd > 0 && mov.seguroHacia(der.x, der.z); izq = pd < 0 && mov.seguroHacia(-der.x, -der.z) }
    }
    b.setControlState('forward', adelante)
    b.setControlState('sprint', adelante && !this.comiendo)
    b.setControlState('back', atras)
    b.setControlState('left', izq)
    b.setControlState('right', dch)
    b.setControlState('sneak', false)
    // saltos para críticos (solo en suelo firme y si delante no hay vacío)
    const saltar = b.entity.onGround && d < 3.4 && d > 1.6 && Math.random() < this.e.saltos && mov.seguroHacia(fwd.x, fwd.z, 1.6)
    // un escalón de un bloque delante: se salta, como haría cualquiera
    const escalon = adelante && b.entity.onGround && b.entity.isCollidedHorizontally && mov.escalonDelante && mov.escalonDelante(fwd)
    b.setControlState('jump', saltar || escalon)
  }

  /** ¿Se puede ir andando en línea recta hasta allí sin pisar vacío? */
  lineaFirme (a, c) {
    const d = c.minus(a)
    const n = Math.hypot(d.x, d.z)
    const pasos = Math.ceil(n / 0.7)
    for (let i = 1; i < pasos; i++) {
      const p = a.offset(d.x * i / pasos, Math.min(0, d.y * i / pasos), d.z * i / pasos)
      if (!this.mov.pisable(p, 3)) return false
    }
    return true
  }

  // --------------------------------------------------------- objetos ---
  async comer () {
    const b = this.bot
    const m = inv.buscar(b, /golden_apple/)
    if (!m || this.comiendo) return false
    this.comiendo = true
    try {
      await inv.empunar(b, m)
      b.activateItem()
      for (let i = 0; i < 36 && b.heldItem && /golden_apple/.test(b.heldItem.name); i++) await b.waitForTicks(1)
      b.deactivateItem()
      this.stats.manzanas++
      this.log('Me como una manzana de oro.')
    } catch (e) {} finally {
      this.comiendo = false
      await this.prepararArma()
    }
    return true
  }

  /**
   * Ángulo de tiro para alcanzar `destino` con un proyectil (v0 bloques/tick, gravedad g, rozamiento 0.99).
   * Devuelve { pitch, ticks } o null si no llega.
   */
  tiro (destino, v0, g) {
    const o = this.ojo()
    const dx = Math.hypot(destino.x - o.x, destino.z - o.z)
    const dy = destino.y - o.y
    let mejor = null
    for (let p = -30; p <= 45; p += 0.5) {
      const r = p * RAD
      let x = 0; let y = 0; let vx = Math.cos(r) * v0; let vy = Math.sin(r) * v0
      for (let t = 1; t < 120; t++) {
        x += vx; y += vy
        vx *= 0.99; vy = vy * 0.99 - g
        if (x >= dx) {
          const err = Math.abs(y - dy)
          if (!mejor || err < mejor.err) mejor = { pitch: r, ticks: t, err }
          break
        }
        if (y < dy - 30) break
      }
    }
    return mejor && mejor.err < 1.2 ? mejor : null
  }

  /** Dispara una flecha con el arco cargado del todo (1 s), apuntando con caída y adelanto. */
  async disparar (obj, { cancelar = () => false } = {}) {
    const b = this.bot
    const arco = inv.buscar(b, /^bow$/)
    if (!arco || !inv.buscar(b, /^arrow$/) || !this.veo(obj)) return false
    await inv.empunar(b, arco)
    b.activateItem()
    let ok = true
    for (let t = 0; t < 22; t++) {
      if (cancelar() || !b.entities[obj.id] || !this.esJugadorReal(obj)) { ok = false; break }
      const sol = this.tiro(obj.position.offset(0, 1.1, 0), 3.0, 0.05)
      if (sol) {
        const v = this.velocidad(obj)
        const p = obj.position.offset(v.x * sol.ticks, 1.1, v.z * sol.ticks)
        const s2 = this.tiro(p, 3.0, 0.05) || sol
        const o = this.ojo()
        this.mov.girar(yawHacia(p.x - o.x, p.z - o.z) + azar(-0.6, 0.6) * RAD, s2.pitch + azar(-0.4, 0.4) * RAD, 18)
      }
      await b.waitForTicks(1)
    }
    b.deactivateItem()
    if (ok) this.stats.flechas++
    await this.prepararArma()
    return ok
  }

  /** Bola de nieve o huevo para empujarle (muy útil si está al borde). */
  async lanzar (obj, re = /snowball|^egg$/) {
    const b = this.bot
    const it = inv.buscar(b, re)
    if (!it || !this.veo(obj)) return false
    const sol = this.tiro(obj.position.offset(0, 1.0, 0), 1.5, 0.03)
    if (!sol) return false
    await inv.empunar(b, it)
    const o = this.ojo()
    const v = this.velocidad(obj)
    const p = obj.position.offset(v.x * sol.ticks, 1, v.z * sol.ticks)
    for (let i = 0; i < 12; i++) {
      if (this.mov.girar(yawHacia(p.x - o.x, p.z - o.z), sol.pitch, 26) < 3) break
      await b.waitForTicks(1)
    }
    b.activateItem()
    await esperar(azar(120, 220))
    await this.prepararArma()
    return true
  }

  resumen () {
    return { ...this.stats, estilo: this.nombreEstilo, objetivo: this.objetivo ? this.objetivo.username : null, comiendo: this.comiendo }
  }
}

module.exports = { Combate, ESTILOS, ALCANCE, rayoCaja, cajaDe }
