'use strict'
/*
 * Base de los cerebros de Bedwars y Skywars: reflejos (si alguien le ataca, pelea), tareas que se pueden
 * interrumpir, órdenes rápidas del dueño por el chat, poner y romper bloques mirándolos, recoger objetos.
 * Cada juego decide qué tarea toca (elegirTarea) y la IA de PilotoPC puede proponer un plan (/plan).
 */
const { Vec3 } = require('vec3')
const { goals } = require('mineflayer-pathfinder')
const { Movimiento, solido, libre } = require('./movimiento')
const { Combate } = require('./combate')
const inv = require('./inventario')
const { esperar, azar, norm, Cancelado } = require('./util')

const CARAS = [new Vec3(0, -1, 0), new Vec3(1, 0, 0), new Vec3(-1, 0, 0), new Vec3(0, 0, 1), new Vec3(0, 0, -1), new Vec3(0, 1, 0)]
const ESTILOS = ['agresivo', 'equilibrado', 'defensivo']

// bloques que hacen algo al hacer clic derecho (para poner un bloque encima hay que ir agachado)
const INTERACTIVOS = /bed|chest|crafting_table|workbench|furnace|door|trapdoor|fence_gate|lever|button|anvil|enchanting_table|brewing_stand|hopper|dispenser|dropper|beacon|noteblock|jukebox|cake|repeater|comparator|daylight/

class Cerebro {
  constructor (ctx) {
    Object.assign(this, ctx)   // bot, det, cfg, perfil, diario, estado, log, evento
    this.parado = false
    this.turno = 0             // cambia al interrumpir: las tareas en marcha lo notan y paran
    this.tarea = null
    this.plan = null
    this.ordenes = []
    this.t0 = Date.now()
    this.estilo = this.estiloBase()
    this.mov = new Movimiento(this.bot, { log: this.log, puente: this.modoPuente(this.estilo) })
    this.com = new Combate(this.bot, { mov: this.mov, det: this.det, cfg: this.cfg, log: this.log })
    this.com.estilo(this.estilo)
    this.registroTareas = []
    // si le pegan deja lo que hace y se defiende (salvo con la cama enemiga casi rota y vida de sobra)
    this._golpeado = (quien) => { if (quien && this.tarea !== 'pelear' && !(this.rompiendoCama && this.bot.health > 9)) this.interrumpir('me atacan') }
    this.bot.on('pro:golpeado', this._golpeado)
    this.vigia = setInterval(() => { try { this.vigilar() } catch (e) {} }, 200)
  }

  // ------------------------------------------------------------ estado ---
  estiloBase () {
    const e = this.cfg.estilo === 'adaptativo' ? (this.cfg.estilo_partida || 'equilibrado') : this.cfg.estilo
    return ESTILOS.includes(e) ? e : 'equilibrado'
  }

  cambiarEstilo (e, motivo) {
    if (!ESTILOS.includes(e) || e === this.estilo) return
    this.estilo = e
    this.com.estilo(e)
    this.mov.modoPuente = this.modoPuente(e)
    this.log(`Cambio a estilo ${e}${motivo ? ' (' + motivo + ')' : ''}.`)
    this.evento('estilo', { estilo: e, motivo })
  }

  /** Cómo hace los puentes: lo que diga el ajuste `puente` o, si no, según el estilo (godbridge salvo en defensivo). */
  modoPuente (estilo) {
    if (['god', 'rapido', 'seguro'].includes(this.cfg.puente)) return this.cfg.puente
    return estilo === 'defensivo' ? 'rapido' : 'god'
  }

  activo () {
    return !this.parado && this.estado.conectado && (this.det.fase === 'partida' || this.det.fase === 'muerto')
  }

  segundos () { return (Date.now() - (this.det.inicio || this.t0)) / 1000 }

  /** Función para pasar a las tareas: true cuando hay que dejarlo (interrupción, fin de partida...). */
  cancelador (extra) {
    const t = this.turno
    return () => !this.activo() || this.det.fase !== 'partida' || this.turno !== t || (extra ? extra() : false)
  }

  interrumpir (motivo) {
    this.turno++
    this.motivoInterrupcion = motivo
    try { this.bot.pathfinder.setGoal(null) } catch (e) {}
    try { if (this.bot.currentWindow) this.bot.closeWindow(this.bot.currentWindow) } catch (e) {}
  }

  parar (motivo) {
    if (this.parado) return
    this.parado = true
    clearInterval(this.vigia)
    this.bot.removeListener('pro:golpeado', this._golpeado)
    try { this.bot.pathfinder.setGoal(null) } catch (e) {}
    this.mov.cerrar()
    this.com.cerrar()
    this.log(`Cerebro parado (${motivo}).`)
  }

  /** Reflejos cada 200 ms: si aparece una amenaza cerca, se deja lo que esté haciendo. */
  vigilar () {
    if (!this.activo() || this.det.fase !== 'partida' || !this.bot.entity) return
    if (!this.mov.puenteando) this.mov.modoPuente = this.modoPuente(this.estilo)   // por si lo cambian desde la app
    if (this.tarea !== 'pelear') {
      // rompiendo una cama o haciendo puente solo se para si alguien está ya encima; si no, en cuanto se acerca
      const enfocado = this.rompiendoCama ? 2.8 : this.mov.puenteando ? 3.5 : null
      const a = this.com.amenaza(enfocado || this.rangoAmenaza())
      if (this.quierePelear(a)) this.interrumpir((enfocado ? 'amenaza encima: ' : 'amenaza: ') + a.username)
    }
    if (this.vigilarJuego) this.vigilarJuego()
  }

  /** ¿Toca pelear con esta amenaza? Recién huido, solo si le vuelve a pegar. */
  quierePelear (a) { return !!a && (Date.now() > (this.huidaHasta || 0) || !!this.com.ultimoAgresor(800)) }

  rangoAmenaza () { return { agresivo: 9, equilibrado: 7, defensivo: 6 }[this.estilo] }

  // ------------------------------------------------------------ bucle ---
  async jugar () {
    this.log(`Empiezo a jugar a ${this.nombreJuego} (estilo ${this.estilo}).`)
    await this.alEmpezar()
    while (this.activo()) {
      if (this.det.fase === 'muerto') { await this.esperarReaparecer(); continue }
      let t = null
      try { t = await this.elegirTarea() } catch (e) { this.log('No sé qué hacer:', e.message) }
      if (!t) { await esperar(400); continue }
      this.tarea = t.nombre
      this.estado.accion = t.texto || t.nombre
      if (this.registroTareas[this.registroTareas.length - 1] !== t.nombre) {
        this.registroTareas.push(t.nombre)
        if (this.registroTareas.length > 40) this.registroTareas.shift()
        this.evento('tarea', { tarea: t.nombre, texto: t.texto })
      }
      const cancelar = this.cancelador()
      try { await t.fn(cancelar) } catch (e) {
        if (!(e instanceof Cancelado) && !/goal was changed|path was stopped|cancel/i.test(e.message || '')) this.log(`Fallo en «${t.nombre}»:`, e.message)
      }
      this.mov.soltar()
      this.tarea = null
      await esperar(60)
    }
    this.log('Fin de mi parte de la partida.')
  }

  async esperarReaparecer () {
    this.estado.accion = 'muerto: esperando a reaparecer'
    this.mov.soltar()
    const t0 = Date.now()
    while (this.activo() && this.det.fase === 'muerto' && Date.now() - t0 < 20000) await esperar(300)
    if (this.det.fase === 'partida') {
      await esperar(azar(400, 900))
      if (this.alReaparecer) await this.alReaparecer()
    }
  }

  // ------------------------------------------------------------ pelear ---
  async pelear (obj, cancelar, opciones = {}) {
    this.tarea = 'pelear'
    this.estado.accion = `peleando con ${obj.username}`
    this.evento('pelea', { contra: obj.username })
    const sigue = () => !this.activo() || this.det.fase !== 'partida' || (cancelar && cancelar() && this.tarea !== 'pelear')
    // ya huía y me sigue pegando: escapar no funciona, así que me doy la vuelta y peleo hasta el final
    if (Date.now() < (this.huidaHasta || 0) && this.com.ultimoAgresor(800)) {
      if (!opciones.sinHuir) this.log(`${obj.username} me persigue: me doy la vuelta y peleo.`)
      opciones = { ...opciones, sinHuir: true }
    }
    let r = await this.com.pelear(obj, { cancelar: sigue, ...opciones })
    // al otro lado de un hueco pequeño: unos bloques de puente hacia él y a seguir (lo que haría cualquiera)
    if (r === 'inalcanzable' && this.bot.entities[obj.id] && !sigue() && this.estilo !== 'defensivo' && inv.bloques(this.bot) >= 6) {
      const d = obj.position.distanceTo(this.bot.entity.position)
      if (d < 14 && Math.abs(obj.position.y - this.bot.entity.position.y) < 2.5) {
        this.log(`${obj.username} está al otro lado del vacío: puente corto hacia él.`)
        const p = await this.mov.puente(obj.position, { rango: 1.8, maxBloques: 14, tiempo: 15000, cancelar: sigue })
        if (p.ok && this.bot.entities[obj.id] && !sigue()) {
          this.com.inalcanzables.delete(obj.id)
          r = await this.com.pelear(obj, { cancelar: sigue, ...opciones })
        }
      }
    }
    this.log(`Pelea con ${obj.username}: ${r}.`)
    if (r === 'huyo') { this.huidaHasta = Date.now() + 3000; await this.huir() }
    if (r === 'inalcanzable' || r === 'lejos') await this.distancia(obj)
    return r
  }

  /** Con el enemigo lejos o al otro lado del vacío: arco o bolas de nieve si los hay. */
  async distancia (obj) {
    if (!this.bot.entities[obj.id] || !this.com.veo(obj)) return false
    const d = this.com.distancia(obj)
    if (d > 8 && d < 40 && inv.buscar(this.bot, /^bow$/) && inv.buscar(this.bot, /^arrow$/)) return this.com.disparar(obj, { cancelar: this.cancelador() })
    if (d > 4 && d < 20 && inv.buscar(this.bot, /snowball|^egg$/)) return this.com.lanzar(obj)
    return false
  }

  /** Poca vida: apartarse del enemigo hacia dentro del suelo firme (y comer si hay). */
  async huir () {
    const b = this.bot
    const a = this.com.ultimoAgresor() || this.com.enemigos(8)[0]
    const casa = this.casa && this.casa()
    if (casa && b.entity.position.distanceTo(casa) > 6) { await this.mov.ir(casa, { rango: 2, tiempo: 6000 }); return }
    if (!a) return
    const p = b.entity.position
    const dx = p.x - a.position.x; const dz = p.z - a.position.z
    const n = Math.hypot(dx, dz) || 1
    const destino = p.offset(dx / n * 6, 0, dz / n * 6)
    if (this.mov.pisable(destino, 3)) await this.mov.ir(destino, { rango: 1.5, tiempo: 3000 })
    if (inv.buscar(b, /golden_apple/)) await this.com.comer()
  }

  // ------------------------------------------------------------ bloques ---
  /** Pone un bloque en la casilla `c` apoyándolo en un vecino que tenga a mano, mirando antes a su cara. */
  async ponerBloque (c, { preferir = null, cancelar = () => false } = {}) {
    const b = this.bot
    if (solido(b.blockAt(c))) return true
    if (!libre(b.blockAt(c))) return false
    const bloque = (preferir && inv.buscar(b, preferir)) || inv.mejorBloque(b)
    if (!bloque) return false
    // que no sea donde está su propio cuerpo
    const p = b.entity.position
    if (c.x + 1 > p.x - 0.3 && c.x < p.x + 0.3 && c.z + 1 > p.z - 0.3 && c.z < p.z + 0.3 && c.y + 1 > p.y && c.y < p.y + 1.8) return false
    const ojo = p.offset(0, b.entity.eyeHeight || 1.62, 0)
    let mejor = null
    for (const cara of CARAS) {
      const ref = b.blockAt(c.minus(cara))
      if (!solido(ref)) continue
      const punto = ref.position.offset(0.5 + cara.x * 0.5, 0.5 + cara.y * 0.5, 0.5 + cara.z * 0.5)
      // una cama, un cofre, una puerta... se usan al hacer clic: mejor otro apoyo; si no hay, agachado
      const usable = INTERACTIVOS.test(ref.name)
      const d = punto.distanceTo(ojo) + (usable ? 3 : 0)
      if (punto.distanceTo(ojo) > 4.4) continue
      if (!mejor || d < mejor.d) mejor = { ref, cara, punto, d, usable }
    }
    if (!mejor || cancelar()) return false
    await inv.empunar(b, bloque)
    await this.mov.mirar(mejor.punto, { tolerancia: 5, maxTicks: 12 })
    if (mejor.usable) { b.setControlState('sneak', true); await b.waitForTicks(2) }
    try {
      await b._placeBlockWithOptions(mejor.ref, mejor.cara, { forceLook: 'ignore', swingArm: 'right' })
      return true
    } catch (e) { return false } finally { if (mejor.usable) b.setControlState('sneak', false) }
  }

  /** Rompe un bloque con la mejor herramienta, mirándolo antes. */
  async romper (bloque, cancelar = () => false) {
    const b = this.bot
    if (!bloque || cancelar()) return false
    const herr = b.pathfinder.bestHarvestTool(bloque)
    if (herr) await inv.empunar(b, herr)
    else if (b.heldItem && /sword/.test(b.heldItem.name)) {
      const otro = b.inventory.items().find((i) => !/sword|bow/.test(i.name))
      if (otro) await inv.empunar(b, otro)
    }
    await this.mov.mirar(bloque.position.offset(0.5, 0.5, 0.5), { tolerancia: 6, maxTicks: 12 })
    if (cancelar()) return false
    try { await b.dig(bloque, 'ignore'); return true } catch (e) { return false }
  }

  /** Ir deprisa a un punto cercano: en línea recta si el suelo es firme (como cualquiera); si no, con el buscador de caminos. */
  async acercarse (punto, { rango = 3.8, tiempo = 3000, cancelar = () => false } = {}) {
    const b = this.bot
    const t0 = Date.now()
    const ojo = () => b.entity.position.offset(0, b.entity.eyeHeight || 1.62, 0)
    try {
      while (Date.now() - t0 < tiempo && !cancelar()) {
        if (ojo().distanceTo(punto) <= rango) return true
        if (!this.com.lineaFirme(b.entity.position, punto)) {
          this.mov.soltar()
          return await this.mov.ir(punto, { rango: Math.max(1.5, rango - 1.2), tiempo: Math.max(1000, tiempo - (Date.now() - t0)) })
        }
        const a = this.mov.angulosA(punto)
        this.mov.girar(a.yaw, Math.max(-0.6, Math.min(0.6, a.pitch)))
        b.setControlState('forward', true)
        b.setControlState('sprint', true)
        b.setControlState('jump', b.entity.onGround && b.entity.isCollidedHorizontally)   // un escalón de un bloque
        await b.waitForTicks(1)
      }
      return ojo().distanceTo(punto) <= rango
    } finally { this.mov.soltar() }
  }

  /** Lo primero que hay en línea recta entre los ojos y `punto` (para romper defensas en orden). */
  primeroEnMedio (punto) {
    const b = this.bot
    const o = b.entity.position.offset(0, b.entity.eyeHeight || 1.62, 0)
    const d = punto.minus(o)
    const largo = d.norm()   // antes de normalize(), que cambia el propio vector
    return b.world.raycast(o, d.normalize(), largo + 0.5, (x) => x.boundingBox === 'block' || /bed/.test(x.name))
  }

  // ------------------------------------------------------------ objetos ---
  objetosSueltos (re, centro, radio = 8) {
    const r = []
    for (const e of Object.values(this.bot.entities)) {
      if (!e.position || e.position.distanceTo(centro) > radio) continue
      if (e.name !== 'item' && e.name !== 'Item' && e.displayName !== 'Item') continue
      let it = null
      try { it = e.getDroppedItem() } catch (x) {}
      if (it && (!re || re.test(it.name))) r.push({ e, it })
    }
    return r
  }

  /** Pasa por encima de los objetos sueltos cercanos para cogerlos. */
  async recoger (re, centro, { radio = 6, cancelar = () => false, max = 8 } = {}) {
    for (let i = 0; i < max && !cancelar(); i++) {
      const p = this.bot.entity.position
      const lista = this.objetosSueltos(re, centro, radio).sort((a, b) => a.e.position.distanceTo(p) - b.e.position.distanceTo(p))
      if (!lista.length) return
      const o = lista[0].e.position
      if (!this.mov.pisable(o, 3)) return
      try {
        this.bot.pathfinder.setGoal(null)
        await this.mov.ir(o, { rango: 0.5, tiempo: 4000 })
      } catch (e) {}
      await esperar(120)
    }
  }

  // ------------------------------------------------------------ dueño y plan ---
  /** Órdenes cortas del dueño por el chat (no hace falta la IA para esto). */
  alChat (c) {
    const dueno = String(this.cfg.dueno || '').toLowerCase()
    if (!dueno || c.de.toLowerCase() !== dueno) return
    const t = norm(c.texto)
    let orden = null
    if (/\b(defiende|defend|protege|a casa|vuelve|home)\b/.test(t)) orden = { tipo: 'defender' }
    else if (/\b(ataca|attack|rush|a por)\b/.test(t)) orden = { tipo: 'atacar', color: (t.match(/\b(rojo|red|azul|blue|verde|green|amarillo|yellow|aqua|celeste|blanco|white|rosa|pink|gris|gray)\b/) || [])[1] || null }
    else if (/\b(ven|sigueme|follow|aqui|come)\b/.test(t)) orden = { tipo: 'seguir' }
    else if (/\b(diamantes?|diamonds?)\b/.test(t)) orden = { tipo: 'diamantes' }
    else if (/\b(esmeraldas?|emeralds?|centro|mid)\b/.test(t)) orden = { tipo: 'centro' }
    else if (/\b(agresivo|aggressive)\b/.test(t)) orden = { tipo: 'estilo', estilo: 'agresivo' }
    else if (/\b(defensivo|defensive)\b/.test(t)) orden = { tipo: 'estilo', estilo: 'defensivo' }
    else if (/\b(equilibrado|normal|balanced)\b/.test(t)) orden = { tipo: 'estilo', estilo: 'equilibrado' }
    if (!orden) return
    orden.t = Date.now()
    if (orden.tipo === 'estilo') { this.cambiarEstilo(orden.estilo, 'me lo pide ' + c.de); return }
    this.plan = { ...orden, de: 'dueño' }
    this.log(`Orden de ${c.de}: ${orden.tipo}${orden.color ? ' ' + orden.color : ''}.`)
    this.evento('orden', { de: c.de, orden })
    this.interrumpir('orden del dueño')
  }

  /** Plan de la IA de PilotoPC: { tipo: 'atacar'|'defender'|'diamantes'|'centro'|'granja'|'seguir', color?, estilo? } */
  alPlan (p) {
    if (!p) return
    if (p.estilo) this.cambiarEstilo(p.estilo, 'estrategia de la IA')
    if (p.tipo) { this.plan = { ...p, t: Date.now(), de: 'ia' }; if (p.urgente) this.interrumpir('plan de la IA') }
  }

  planVigente (ms = 90000) {
    if (!this.plan || Date.now() - this.plan.t > ms) return null
    return this.plan
  }

  /** Seguir al dueño (modo «contigo en su equipo»). */
  async seguirDueno (cancelar) {
    const d = this.cfg.dueno && this.bot.players[this.cfg.dueno]
    if (!d || !d.entity) { await esperar(1000); return }
    this.bot.pathfinder.setGoal(new goals.GoalFollow(d.entity, 2.5), true)
    const t0 = Date.now()
    while (!cancelar() && Date.now() - t0 < 15000) await esperar(300)
    this.bot.pathfinder.setGoal(null)
  }

  resumenBase () {
    return {
      juego: this.nombreJuego, estilo: this.estilo, tarea: this.tarea, plan: this.planVigente() ? this.plan.tipo : null,
      combate: this.com.resumen(), movimiento: this.mov.stats, inventario: inv.resumen(this.bot), tareas: this.registroTareas.slice(-8)
    }
  }
}

module.exports = { Cerebro, CARAS, ESTILOS }
