'use strict'
/*
 * Cerebro de Bedwars. Mira el mapa al empezar (su cama, su generador, la tienda, las mejoras, las camas
 * enemigas y los generadores de diamante y esmeralda) y en cada momento elige qué hacer:
 *   pelear si le atacan → defender la cama → seguir la orden del dueño o el plan de la IA → comprar →
 *   mejoras → tapar la cama → atacar una cama → ir a por diamantes → recoger en el generador.
 * Los estilos cambian las prioridades: agresivo (rush temprano, bolas de fuego), equilibrado, defensivo.
 */
const { Vec3 } = require('vec3')
const { Cerebro } = require('./cerebro')
const { solido } = require('./movimiento')
const inv = require('./inventario')
const menus = require('./menus')
const { esperar, azar, norm } = require('./util')
const { escanear } = require('./mundo')

const MONEDA = { iron: /^iron_ingot$/, gold: /^gold_ingot$/, diamond: /^diamond$/, emerald: /^emerald$/ }
const NIVEL_ARMADURA = { leather: 0, chainmail: 1, iron: 2, diamond: 3 }

// Artículos de la tienda: cómo se llaman (EN/ES), en qué pestaña están y cuándo los quiere.
const ART = {
  lana: { re: /^(wool|lana)$/, cat: /^(blocks?|bloques?)$/ },
  piedra_end: { re: /^(end ?stone|piedra del end)$/, cat: /^(blocks?|bloques?)$/ },
  espada_piedra: { re: /^(stone sword|espada de piedra)$/, cat: /^(melee|cuerpo a cuerpo|armas?)$/ },
  espada_hierro: { re: /^(iron sword|espada de hierro)$/, cat: /^(melee|cuerpo a cuerpo|armas?)$/ },
  espada_diamante: { re: /^(diamond sword|espada de diamante)$/, cat: /^(melee|cuerpo a cuerpo|armas?)$/ },
  malla: { re: /(chainmail|malla)/, cat: /^(armou?r|armadura)$/ },
  armadura_hierro: { re: /(iron armou?r|armadura de hierro)/, cat: /^(armou?r|armadura)$/ },
  armadura_diamante: { re: /(diamond armou?r|armadura de diamante)/, cat: /^(armou?r|armadura)$/ },
  tijeras: { re: /(shears|tijeras)/, cat: /^(tools?|herramientas?)$/ },
  pico: { re: /(pickaxe|pico)/, cat: /^(tools?|herramientas?)$/ },
  manzana: { re: /^(golden apple|manzana de oro)$/, cat: /^(utility|utilidad|utilidades)$/ },
  bola: { re: /^(fireball|fire charge|bola de fuego)$/, cat: /^(utility|utilidad|utilidades)$/ },
  perla: { re: /^(ender pearl|perla de ender|perla)$/, cat: /^(utility|utilidad|utilidades)$/ },
  arco: { re: /^(bow|arco)$/, cat: /^(ranged|a distancia|arcos?)$/ },
  flechas: { re: /^(arrows?|flechas?)$/, cat: /^(ranged|a distancia|arcos?)$/ }
}

// Listas de la compra por estilo: [artículo, condición(s)] en orden de prioridad.
const LISTAS = {
  agresivo: [
    ['lana', (s) => s.bloques < 24], ['espada_piedra', (s) => s.arma < 5], ['lana', (s) => s.bloques < s.bloquesAtaque],
    ['bola', (s) => s.bolas < 1], ['malla', (s) => s.armadura < 1], ['lana', (s) => s.bloques < 48], ['tijeras', (s) => !s.tijeras],
    ['espada_hierro', (s) => s.arma < 6], ['manzana', (s) => s.manzanas < 1], ['armadura_hierro', (s) => s.armadura < 2],
    ['perla', (s) => s.perlas < 1 && s.armadura >= 1], ['espada_diamante', (s) => s.arma < 7], ['armadura_diamante', (s) => s.armadura < 3],
    ['bola', (s) => s.bolas < 3 && s.armadura >= 1]
  ],
  equilibrado: [
    ['lana', (s) => s.bloques < 24], ['espada_piedra', (s) => s.arma < 5], ['malla', (s) => s.armadura < 1],
    ['lana', (s) => s.bloques < Math.max(s.bloquesAtaque, s.defensaPendiente ? 48 : 40)], ['tijeras', (s) => !s.tijeras], ['manzana', (s) => s.manzanas < 1],
    ['espada_hierro', (s) => s.arma < 6], ['armadura_hierro', (s) => s.armadura < 2], ['pico', (s) => !s.pico],
    ['arco', (s) => !s.arco && s.oro >= 14], ['flechas', (s) => s.arco && s.flechas < 16], ['manzana', (s) => s.manzanas < 2],
    ['espada_diamante', (s) => s.arma < 7], ['armadura_diamante', (s) => s.armadura < 3], ['perla', (s) => s.perlas < 1]
  ],
  defensivo: [
    ['lana', (s) => s.bloques < 32], ['piedra_end', (s) => s.defensaPendiente && s.piedraEnd < 24], ['malla', (s) => s.armadura < 1],
    ['espada_piedra', (s) => s.arma < 5], ['lana', (s) => s.bloques < Math.max(48, s.bloquesAtaque)], ['pico', (s) => !s.pico],
    ['armadura_hierro', (s) => s.armadura < 2], ['manzana', (s) => s.manzanas < 2], ['arco', (s) => !s.arco],
    ['flechas', (s) => s.arco && s.flechas < 24], ['espada_hierro', (s) => s.arma < 6], ['tijeras', (s) => !s.tijeras],
    ['armadura_diamante', (s) => s.armadura < 3], ['espada_diamante', (s) => s.arma < 7]
  ]
}

const MEJORAS = {
  afilado: /(sharp|afilad)/, proteccion: /(reinforced|protection|armadura reforzada|proteccion)/,
  forja: /(forge|forja)/, curacion: /(heal pool|curacion|estanque)/
}
const ORDEN_MEJORAS = {
  agresivo: ['afilado', 'proteccion', 'forja', 'curacion'],
  equilibrado: ['afilado', 'proteccion', 'forja', 'curacion'],
  defensivo: ['proteccion', 'curacion', 'forja', 'afilado']
}

class Bedwars extends Cerebro {
  constructor (ctx) {
    super(ctx)
    this.nombreJuego = 'Bedwars'
    this.base = null
    this.cama = null
    this.gen = null
    this.camas = []           // todas las camas vistas [{ bloques, centro }]
    this.diamantes = []
    this.esmeraldas = []
    this.defensaHecha = false
    this.capasDefensa = 0
    this.ultimaCompra = 0
    this.ultimasMejoras = 0
    this.ultimoViaje = 0
    this.fallosAtaque = new Map()
    this.camasRotas = 0
    this.sinTienda = 0
  }

  // ------------------------------------------------------------ el mapa ---
  async alEmpezar () {
    await esperar(1200)
    this.base = this.bot.entity.position.clone()
    await this.verMapa()
    // el generador: donde aparecen los lingotes de hierro cerca de la base
    for (let i = 0; i < 8 && !this.gen; i++) {
      const it = this.objetosSueltos(/iron_ingot|gold_ingot/, this.base, 16)
      if (it.length) this.gen = it[0].e.position.clone()
      else await esperar(500)
    }
    if (!this.gen) {
      const bloque = this.bot.findBlock({ matching: (b) => b.name === 'iron_block', maxDistance: 14, point: this.base })
      this.gen = bloque ? bloque.position.offset(0.5, 1, 0.5) : this.base.clone()
    }
    this.log(`Mapa: cama ${this.cama ? this.cama.centro.floored() : '¿?'}, generador ${this.gen.floored()}, ` +
      `${this.camas.length - (this.cama ? 1 : 0)} camas enemigas, ${this.diamantes.length} diamantes, ${this.esmeraldas.length} esmeraldas.`)
    this.evento('mapa', { cama: !!this.cama, enemigas: this.camas.length - (this.cama ? 1 : 0), diamantes: this.diamantes.length, esmeraldas: this.esmeraldas.length })
  }

  async verMapa () {
    if (this.viendoMapa) return
    this.viendoMapa = true
    try { await this._verMapa() } catch (e) {} finally { this.viendoMapa = false }
  }

  async _verMapa () {
    const b = this.bot
    // camas y generadores están a la altura de las islas: solo se mira esa franja (y sin congelar el bot)
    const yc = Math.floor(b.entity.position.y)
    const zona = { centro: this.base || b.entity.position, radio: 112, y0: yc - 12, y1: yc + 12 }
    const ids = b.registry.blocksArray.filter((x) => x.name === 'bed' || x.name.endsWith('_bed')).map((x) => x.id)
    const pos = await escanear(b, { ...zona, ids, max: 80 })
    const camas = []
    const usados = new Set()
    for (const p of pos) {
      if (usados.has(p.toString())) continue
      const pareja = pos.find((q) => !usados.has(q.toString()) && q !== p && p.distanceTo(q) === 1)
      const bloques = pareja ? [p, pareja] : [p]
      bloques.forEach((x) => usados.add(x.toString()))
      const c = bloques.reduce((a, x) => a.plus(x), new Vec3(0, 0, 0)).scaled(1 / bloques.length).offset(0.5, 0, 0.5)
      camas.push({ bloques, centro: c })
    }
    this.camas = camas
    if (!this.cama && this.base) {
      let mejor = null
      for (const c of camas) if (c.centro.distanceTo(this.base) < 22 && (!mejor || c.centro.distanceTo(this.base) < mejor.centro.distanceTo(this.base))) mejor = c
      this.cama = mejor
    }
    // generadores de diamante y esmeralda: el bloque del suelo o el letrero flotante
    const gens = async (nombreBloque, re) => {
      const def = b.registry.blocksByName[nombreBloque]
      const r = (await escanear(b, { ...zona, ids: def ? [def.id] : [], max: 12 })).map((p) => p.offset(0.5, 1, 0.5))
      for (const e of Object.values(b.entities)) {
        if (!/armor_?stand/i.test(e.name || '')) continue
        const n = norm(menus.nombreEntidad(b, e))
        if (re.test(n) && !r.some((p) => p.distanceTo(e.position) < 4)) r.push(e.position.offset(0, -2, 0))
      }
      return r
    }
    this.diamantes = await gens('diamond_block', /^(diamond|diamante)s?$/)
    this.esmeraldas = await gens('emerald_block', /^(emerald|esmeralda)s?$/)
  }

  camaExiste (c) { return c.bloques.some((p) => { const x = this.bot.blockAt(p); return x && /bed/.test(x.name) }) }

  esMia (c) { return !!this.cama && c.centro.distanceTo(this.cama.centro) < 1.5 }

  camasEnemigas () {
    return this.camas.filter((c) => !this.esMia(c) && this.camaExiste(c))
  }

  casa () { return this.base }

  enCasa () { return this.base && this.bot.entity.position.distanceTo(this.base) < 16 }

  // ------------------------------------------------------------ situación ---
  situacion () {
    const b = this.bot
    const r = inv.resumen(b)
    const piernas = b.inventory.slots[7]
    const armadura = piernas ? (NIVEL_ARMADURA[piernas.name.split('_')[0]] || 0) : 0
    return {
      hierro: r.hierro, oro: r.oro, diamantes: r.diamantes, esmeraldas: r.esmeraldas, bloques: r.bloques,
      arma: inv.valorArma(inv.mejorArma(b)), armadura, tijeras: r.tijeras, pico: !!r.pico, manzanas: r.manzanas,
      bolas: r.bolas, perlas: r.perlas, arco: r.arco, flechas: r.flechas, piedraEnd: inv.contar(b, /end_stone|ender_stone/),
      defensaPendiente: !!this.cama && this.det.camaViva && !this.defensaHecha, camaViva: this.det.camaViva, seg: this.segundos(),
      bloquesAtaque: this.bloquesPara(this.objetivoAtaque())
    }
  }

  /** Bloques que hacen falta para llegar a esa cama con puente (en L, de borde a borde, con un poco de margen). */
  bloquesPara (cama) {
    if (!cama) return 12
    const desde = (this.cama && this.cama.centro) || this.base || this.bot.entity.position
    const manhattan = Math.abs(cama.centro.x - desde.x) + Math.abs(cama.centro.z - desde.z)
    return Math.min(64, Math.max(16, Math.round(manhattan - 8)))
  }

  /** ¿Hay algo de la lista que quiera y pueda pagar ya? */
  quiereComprar (s) {
    for (const [id, cond] of LISTAS[this.estilo]) {
      if (!cond(s)) continue
      const precio = PRECIO_ORIENTATIVO[id]
      if (!precio || s[precio[1]] >= precio[0]) return id
    }
    return null
  }

  objetivoAtaque () {
    const p = this.planVigente()
    const camas = this.camasEnemigas().filter((c) => (this.fallosAtaque.get(c.centro.toString()) || 0) < 3)
    const yo = this.bot.entity.position
    camas.sort((a, b) => a.centro.distanceTo(yo) - b.centro.distanceTo(yo))
    if (p && p.tipo === 'atacar' && p.color) {
      // el color no se ve en las camas de 1.8: se elige la que está en la isla de ese equipo si se sabe; si no, la más cercana
      return camas[0] || null
    }
    return camas[0] || null
  }

  listoParaAtacar (s) {
    const hay = this.camasEnemigas().length > 0 || this.com.enemigos(200).length > 0
    if (!hay) return false
    if (!s.camaViva) return s.bloques >= 12
    const hacen = s.bloquesAtaque   // con menos se queda a medio puente
    switch (this.estilo) {
      case 'agresivo': return s.bloques >= Math.max(20, hacen) && (s.arma >= 5 || s.seg > 60)
      case 'defensivo': return s.bloques >= Math.max(32, hacen) && s.armadura >= 2 && s.arma >= 5 && (s.seg > 240 || this.camasEnemigas().length <= 1)
      default: return s.bloques >= Math.max(28, hacen) && s.arma >= 5 && s.armadura >= 1 && (this.defensaHecha || !this.cama)
    }
  }

  quiereDiamantes (s) {
    if (!this.diamantes.length || s.bloques < 20 || Date.now() - this.ultimoViaje < 120000) return false
    if (this.estilo === 'agresivo') return false
    return s.seg > 60 && s.armadura >= 1 && (this.defensaHecha || !s.camaViva) && s.diamantes < 6
  }

  /** Enemigo junto a mi cama (que se vea). */
  invasorCama () {
    if (!this.cama || !this.det.camaViva) return null
    for (const e of this.com.enemigos(64)) {
      if (e.position.distanceTo(this.cama.centro) < 9 && this.com.veo(e)) return e
    }
    return null
  }

  vigilarJuego () {
    if (this.tarea === 'pelear' || this.tarea === 'defender') return
    const i = this.invasorCama()
    if (i && this.bot.entity.position.distanceTo(this.cama.centro) < 40) this.interrumpir('¡están en mi cama!')
    if (!this.det.camaViva && this.cfg.estilo === 'adaptativo' && this.estilo === 'defensivo') this.cambiarEstilo('agresivo', 'sin cama no hay nada que defender')
  }

  // ------------------------------------------------------------ elegir ---
  async elegirTarea () {
    const b = this.bot
    if (!this.base) return null
    if (Math.random() < 0.1) this.verMapa()
    const s = this.situacion()
    const a = this.com.amenaza(this.rangoAmenaza())
    if (this.quierePelear(a)) return { nombre: 'pelear', texto: `peleando con ${a.username}`, fn: (c) => this.pelear(a, c) }
    const inv_ = this.invasorCama()
    if (inv_) return { nombre: 'defender', texto: 'defendiendo mi cama', fn: (c) => this.defender(inv_, c) }

    // bola de fuego a quien venga por un puente
    if (inv.buscar(b, /fire_charge|fireball/) && this.estilo !== 'defensivo' && Date.now() - (this.ultimaBola || 0) > 4000) {
      const e = this.com.enemigos(30).find((x) => this.com.distancia(x) > 7 && this.com.veo(x, true) && this.mov.vacioEn(x.position, 6))
      if (e) return { nombre: 'bola', texto: `bola de fuego a ${e.username}`, fn: () => this.bola(e) }
    }

    const plan = this.planVigente()
    if (plan) {
      if (plan.tipo === 'seguir') return { nombre: 'seguir', texto: `siguiendo a ${this.cfg.dueno}`, fn: (c) => this.seguirDueno(c) }
      if (plan.tipo === 'defender') {
        if (!this.enCasa()) return { nombre: 'volver', texto: 'volviendo a casa', fn: (c) => this.volver(c) }
        if (s.defensaPendiente && s.bloques >= 8) return { nombre: 'tapar', texto: 'tapando la cama', fn: (c) => this.taparCama(c) }
        return { nombre: 'guardia', texto: 'vigilando la cama', fn: (c) => this.guardia(c) }
      }
      if (plan.tipo === 'atacar' && s.bloques >= 12) return { nombre: 'atacar', texto: 'atacando', fn: (c) => this.atacar(c) }
      if (plan.tipo === 'diamantes' && this.diamantes.length && s.bloques >= 16) return { nombre: 'diamantes', texto: 'a por diamantes', fn: (c) => this.viaje(this.diamantes, /^diamond$/, c) }
      if (plan.tipo === 'centro' && this.esmeraldas.length && s.bloques >= 16) return { nombre: 'centro', texto: 'a por esmeraldas', fn: (c) => this.viaje(this.esmeraldas, /^emerald$/, c) }
    }

    const compra = this.quiereComprar(s)
    if (compra && Date.now() - this.sinTienda > 30000) {
      if (this.enCasa()) return { nombre: 'comprar', texto: 'comprando en la tienda', fn: (c) => this.comprar(c) }
      if (s.bloques < 10 || compra !== 'lana') return { nombre: 'volver', texto: 'volviendo a casa a comprar', fn: (c) => this.volver(c) }
    }
    if (this.enCasa() && s.diamantes >= 1 && Date.now() - this.ultimasMejoras > 20000) {
      return { nombre: 'mejoras', texto: 'comprando mejoras de equipo', fn: (c) => this.mejoras(c) }
    }
    if (s.defensaPendiente && s.bloques >= 8 && (this.estilo !== 'agresivo' || s.seg < 90)) {
      if (!this.enCasa()) return { nombre: 'volver', texto: 'volviendo a casa', fn: (c) => this.volver(c) }
      return { nombre: 'tapar', texto: 'tapando la cama', fn: (c) => this.taparCama(c) }
    }
    if (this.listoParaAtacar(s)) return { nombre: 'atacar', texto: 'yendo a atacar', fn: (c) => this.atacar(c) }
    if (this.quiereDiamantes(s)) return { nombre: 'diamantes', texto: 'a por diamantes', fn: (c) => this.viaje(this.diamantes, /^diamond$/, c) }
    if (!this.enCasa()) return { nombre: 'volver', texto: 'volviendo a casa', fn: (c) => this.volver(c) }
    return { nombre: 'granja', texto: 'recogiendo hierro y oro', fn: (c) => this.granja(c) }
  }

  // ------------------------------------------------------------ tareas ---
  async granja (cancelar) {
    if (!this.gen) return
    await this.mov.ir(this.gen, { rango: 0.8, tiempo: 8000 })
    const fin = Date.now() + azar(4000, 7000)
    while (Date.now() < fin && !cancelar()) {
      await this.recoger(/iron_ingot|gold_ingot|diamond|emerald/, this.gen, { radio: 3, cancelar, max: 3 })
      if (Math.random() < 0.15) await this.mov.mirar(this.bot.entity.position.offset(azar(-5, 5), 1.5, azar(-5, 5)), { maxTicks: 6 })
      await esperar(400)
    }
  }

  async volver (cancelar) {
    if (!this.base) return
    const r = await this.mov.llegar(this.base, { rango: 3, cancelar })
    if (!r.ok && !cancelar()) this.log('No consigo volver a casa:', r.motivo)
  }

  async guardia (cancelar) {
    const c = this.cama ? this.cama.centro : this.base
    await this.mov.ir(c, { rango: 3, tiempo: 6000 })
    const fin = Date.now() + 5000
    while (Date.now() < fin && !cancelar()) {
      await this.mov.mirar(c.offset(azar(-8, 8), 1.5, azar(-8, 8)), { maxTicks: 8 })
      await esperar(500)
    }
  }

  async defender (invasor, cancelar) {
    this.tarea = 'defender'
    if (this.bot.entity.position.distanceTo(invasor.position) > 6) {
      await this.mov.llegar(this.cama.centro, { rango: 3, cancelar: () => cancelar() || this.com.distancia(invasor) < 4 })
    }
    if (this.bot.entities[invasor.id]) await this.pelear(invasor, cancelar, { perseguir: 14 })
  }

  async bola (obj) {
    const b = this.bot
    this.ultimaBola = Date.now()
    const bola = inv.buscar(b, /fire_charge|fireball/)
    if (!bola) return
    await inv.empunar(b, bola)
    const punto = obj.position.offset(0, 0.4, 0)
    await this.mov.mirar(punto, { tolerancia: 2.5, maxTicks: 14 })
    b.activateItem()
    await esperar(azar(150, 300))
    b.deactivateItem()
    this.log(`Bola de fuego a ${obj.username}.`)
    await this.com.prepararArma()
  }

  /** Ir a un generador (diamante/esmeralda), esperar a cogerlo y volver. */
  async viaje (lista, re, cancelar) {
    this.ultimoViaje = Date.now()
    const yo = this.bot.entity.position
    const g = lista.slice().sort((a, b) => a.distanceTo(yo) - b.distanceTo(yo))[0]
    if (!g) return
    const r = await this.mov.llegar(g, { rango: 1.2, cancelar })
    if (!r.ok) { this.log('No llego al generador:', r.motivo); return }
    const fin = Date.now() + azar(14000, 22000)
    while (Date.now() < fin && !cancelar()) {
      await this.recoger(re, g, { radio: 3, cancelar, max: 2 })
      await this.mov.ir(g, { rango: 0.8, tiempo: 2000 })
      await esperar(500)
    }
    if (!cancelar()) await this.volver(cancelar)
  }

  // ------------------------------------------------------------ tienda ---
  npc (re) {
    return menus.buscarNPC(this.bot, re, 40)
  }

  async comprar (cancelar) {
    const b = this.bot
    const npc = this.npc(/(item shop|^shop|tienda|comprar|items?$)/)
    if (!npc) { this.log('No veo la tienda.'); this.sinTienda = Date.now(); return }
    let win = await menus.abrirNPC(b, npc, (p, r) => this.mov.ir(p, { rango: r, tiempo: 8000 }))
    if (!win) { this.sinTienda = Date.now(); return }
    let compradas = 0
    const ahorro = new Set()   // monedas que se guardan para algo más importante
    const saltar = new Set()   // artículos que no se han podido comprar en esta visita
    for (let vuelta = 0; vuelta < 14 && !cancelar(); vuelta++) {
      const s = this.situacion()
      let elegido = null
      for (const [id, cond] of LISTAS[this.estilo]) {
        if (saltar.has(id) || !cond(s)) continue
        const precio = PRECIO_ORIENTATIVO[id]
        if (precio && ahorro.has(precio[1])) continue
        if (precio && s[precio[1]] < precio[0]) { ahorro.add(precio[1]); continue }
        elegido = id
        break
      }
      if (!elegido) break
      win = b.currentWindow || win
      const r = await this.comprarArticulo(win, elegido)
      if (r.motivo === 'sin ventana') break
      if (!r.ok) { saltar.add(elegido); continue }
      compradas++
      this.evento('compra', { articulo: elegido })
    }
    menus.cerrar(b)
    this.ultimaCompra = Date.now()
    if (compradas) this.log(`Compras: ${compradas}.`)
    else this.sinTienda = Date.now() - 15000   // no he podido comprar nada: lo dejo un rato
    await inv.ponerArmadura(b)
    await this.com.prepararArma()
  }

  async comprarArticulo (win, id) {
    const b = this.bot
    const art = ART[id]
    if (!win) return { ok: false, motivo: 'sin ventana' }
    const enVentana = (w) => menus.buscar(w, (x) => x.slot > 8 && art.re.test(norm(x.nombre)) && menus.coste(x.lore))
    let x = enVentana(win)
    if (!x) {
      const pest = menus.buscar(win, (y) => art.cat.test(norm(y.nombre)))
      if (pest) { win = await menus.clic(b, win, pest.slot); x = win && enVentana(win) }
    }
    if (!x) {
      if (this.diario) this.diario.desconocido('tienda', `No encuentro «${id}» en la tienda. Hay: ` + menus.itemsVentana(win).map((y) => y.nombre).join(', '))
      return { ok: false, motivo: 'no está' }
    }
    const c = menus.coste(x.lore)
    const moneda = c ? MONEDA[c.moneda] : null
    const antes = moneda ? inv.contar(b, moneda) : -1
    if (c && antes < c.n) return { ok: false, motivo: 'no llega' }
    await menus.clic(b, win, x.slot)
    await esperar(azar(250, 450))
    const ok = moneda ? inv.contar(b, moneda) < antes : true
    return { ok, motivo: ok ? '' : 'no se compró' }
  }

  async mejoras (cancelar) {
    const b = this.bot
    this.ultimasMejoras = Date.now()
    const npc = this.npc(/(upgrade|mejora|team)/)
    if (!npc) return
    let win = await menus.abrirNPC(b, npc, (p, r) => this.mov.ir(p, { rango: r, tiempo: 8000 }))
    if (!win) return
    for (const id of ORDEN_MEJORAS[this.estilo]) {
      if (cancelar()) break
      win = b.currentWindow || win
      const x = menus.buscar(win, (y) => MEJORAS[id].test(norm(y.nombre)))
      if (!x) continue
      const c = menus.coste(x.lore)
      if (!c || c.moneda !== 'diamond') continue   // desbloqueada o no se entiende el precio
      if (inv.contar(b, MONEDA.diamond) < c.n) break   // se guardan los diamantes para la siguiente en orden
      await menus.clic(b, win, x.slot)
      this.log(`Mejora comprada: ${x.nombre}.`)
      this.evento('mejora', { mejora: id })
      await esperar(azar(250, 450))
    }
    menus.cerrar(b)
  }

  // ------------------------------------------------------------ defensa ---
  /** Casillas para tapar la cama: capa 1 pegada a la cama, capa 2 por fuera (desde la altura de la cama hacia arriba). */
  celdasDefensa (capas) {
    const b = this.bot
    const cama = this.cama.bloques
    const y0 = cama[0].y
    const vistas = new Map(cama.map((c) => [c.toString(), 0]))
    let frontera = cama
    const out = []
    for (let capa = 1; capa <= capas; capa++) {
      const nuevas = []
      for (const c of frontera) {
        for (const d of [new Vec3(0, 1, 0), new Vec3(1, 0, 0), new Vec3(-1, 0, 0), new Vec3(0, 0, 1), new Vec3(0, 0, -1)]) {
          const n = c.plus(d)
          const k = n.toString()
          if (vistas.has(k) || n.y < y0) continue
          vistas.set(k, capa)
          nuevas.push(n)
          // sin suelo debajo (borde de la isla) no hace falta tapar
          if (n.y === y0 && !solido(b.blockAt(n.offset(0, -1, 0)))) continue
          out.push({ c: n, capa })
        }
      }
      frontera = nuevas
    }
    // que no tape el generador ni el sitio donde se aparece
    return out.filter((x) => (!this.gen || x.c.distanceTo(this.gen.floored()) > 1.5) && (!this.base || x.c.distanceTo(this.base.floored()) > 1.5))
      .sort((a, b) => a.capa - b.capa || a.c.y - b.c.y)
  }

  async taparCama (cancelar) {
    if (!this.cama) { this.defensaHecha = true; return }
    const capas = this.estilo === 'defensivo' ? 2 : this.estilo === 'agresivo' ? 1 : 2
    const celdas = this.celdasDefensa(capas)
    const pendientes = () => celdas.filter((x) => !solido(this.bot.blockAt(x.c)))
    const centro = this.cama.centro
    // dar la vuelta a la cama poniendo lo que alcance desde cada lado
    const lados = [[1, 0], [0, 1], [-1, 0], [0, -1]].map(([dx, dz]) => centro.offset(dx * (capas + 2), 0, dz * (capas + 2)))
      .filter((p) => this.mov.pisable(p, 2))
      .sort((a, c) => a.distanceTo(this.bot.entity.position) - c.distanceTo(this.bot.entity.position))
    let puestos = 0
    for (const lado of lados) {
      if (cancelar() || !pendientes().length) break
      await this.mov.ir(lado, { rango: 1, tiempo: 6000 })
      for (const x of pendientes()) {
        if (cancelar()) break
        if (!inv.mejorBloque(this.bot)) break
        const preferir = x.capa >= 2 ? /end_stone|ender_stone/ : /wool/
        if (await this.ponerBloque(x.c, { preferir, cancelar })) puestos++
        await esperar(azar(60, 160))
      }
    }
    const quedan = pendientes().length
    this.intentosTapar = (this.intentosTapar || 0) + 1
    this.log(`Cama tapada: ${puestos} bloques, quedan ${quedan} huecos.`)
    // al tercer intento, los huecos que no se pueden tapar se dejan
    if (quedan <= 2 || !inv.mejorBloque(this.bot) || this.intentosTapar >= 3) { this.defensaHecha = true; this.capasDefensa = capas; this.evento('cama_tapada', { capas, bloques: puestos }) }
  }

  // ------------------------------------------------------------ ataque ---
  async atacar (cancelar) {
    const cama = this.objetivoAtaque()
    if (cama) {
      const clave = cama.centro.toString()
      this.log(`Voy a por la cama de ${cama.centro.floored()}.`)
      this.evento('ataque', { cama: [Math.floor(cama.centro.x), Math.floor(cama.centro.y), Math.floor(cama.centro.z)] })
      // ya al lado (p. ej. tras matar al que la defendía): directo a romperla, sin buscar caminos
      const cerca = cama.centro.distanceTo(this.bot.entity.position) <= 7
      const r = cerca ? { ok: true } : await this.mov.llegar(cama.centro, { rango: 3, cancelar })
      if (cancelar()) return
      if (!r.ok && cama.centro.distanceTo(this.bot.entity.position) > 10) {   // a menos, romperCama se acerca solo
        this.fallosAtaque.set(clave, (this.fallosAtaque.get(clave) || 0) + 1)
        this.log('No llego a esa cama:', r.motivo)
        return
      }
      if (await this.romperCama(cama, cancelar)) {
        this.camasRotas++
        this.evento('cama_rota_por_mi', { total: this.camasRotas })
      } else this.fallosAtaque.set(clave, (this.fallosAtaque.get(clave) || 0) + 1)
      // si hay alguien de esa isla cerca, a por él (muerte final si ya no tiene cama)
      const e = this.com.enemigos(14).find((x) => this.com.veo(x))
      if (e && !cancelar()) await this.pelear(e, cancelar)
      return
    }
    // sin camas: cazar a los que quedan
    const e = this.com.enemigos(160)[0]
    if (e) {
      this.log(`A por ${e.username}.`)
      const r = await this.mov.llegar(e.position, { rango: 3, cancelar })
      if (r.ok && this.bot.entities[e.id] && !cancelar()) await this.pelear(e, cancelar)
      return
    }
    // nadie a la vista: ir hacia donde estaban las camas enemigas
    const lejos = this.camas.filter((c) => !this.esMia(c)).sort((a, b) => a.centro.distanceTo(this.bot.entity.position) - b.centro.distanceTo(this.bot.entity.position))[0]
    if (lejos) await this.mov.llegar(lejos.centro, { rango: 4, cancelar })
    else await esperar(1500)
  }

  /** Rompe la defensa en línea recta hasta la cama y la cama. */
  async romperCama (cama, cancelar) {
    this.rompiendoCama = true   // concentrado: solo se para si alguien está encima o le dejan con poca vida
    const t0 = Date.now()
    this.rotura = { rotos: {}, motivo: '' }
    try {
      const ok = await this._romperCama(cama, cancelar)
      const rotos = Object.entries(this.rotura.rotos).map(([n, k]) => `${n}×${k}`).join(', ') || 'nada'
      this.log(`Romper cama: ${ok ? 'ROTA' : 'no (' + (this.rotura.motivo || (cancelar() ? 'interrumpido' : '¿?')) + ')'} en ${((Date.now() - t0) / 1000).toFixed(1)} s; roto: ${rotos}.`)
      return ok
    } finally { this.rompiendoCama = false; this.subido = false }
  }

  async _romperCama (cama, cancelar) {
    const b = this.bot
    const noSeRompe = new Set()
    for (let i = 0; i < 60 && !cancelar(); i++) {
      if (!this.camaExiste(cama)) return true
      const ojo = b.entity.position.offset(0, b.entity.eyeHeight || 1.62, 0)
      const objetivo = cama.bloques.map((p) => p.offset(0.5, 0.3, 0.5)).sort((a, c) => a.distanceTo(ojo) - c.distanceTo(ojo))[0]
      const dist = objetivo.distanceTo(ojo)
      // lo primero entre los ojos y la cama: la cama misma o un bloque de la defensa
      const x = this.primeroEnMedio(objetivo)
      const alcance = x && x.position.offset(0.5, 0.5, 0.5).distanceTo(ojo) <= 4.4
      if (x && alcance && !noSeRompe.has(x.position.toString())) {
        const antes = x.name
        const ok = await this.romper(x, cancelar)
        const ahora = b.blockAt(x.position)
        if (!ok || (ahora && ahora.name === antes)) noSeRompe.add(x.position.toString())
        else this.rotura.rotos[antes] = (this.rotura.rotos[antes] || 0) + 1
        continue
      }
      if (x && alcance) {
        // por aquí no se puede (obsidiana sin pico...): subir un bloque y probar desde arriba
        if (!this.subido) { this.subido = true; await this.mov.pilar(1, { cancelar }); continue }
        this.rotura.motivo = 'no puedo romper ' + x.name
        return false
      }
      if (dist > 4.0) {
        const antes = dist
        await this.acercarse(objetivo, { rango: 3.6, tiempo: 2500, cancelar })
        const despues = objetivo.distanceTo(b.entity.position.offset(0, b.entity.eyeHeight || 1.62, 0))
        if (despues > antes - 0.3 && despues > 4.4) { this.rotura.motivo = `no me acerco (a ${despues.toFixed(1)})`; return false }
        continue
      }
      await esperar(100)
    }
    return !this.camaExiste(cama)
  }

  async alReaparecer () {
    await inv.ponerArmadura(this.bot)
    await this.com.prepararArma()
    if (this.base && this.bot.entity.position.distanceTo(this.base) > 6) this.base = this.bot.entity.position.clone()
  }

  resumen () {
    return {
      ...this.resumenBase(),
      cama_viva: this.det.camaViva, cama_tapada: this.defensaHecha, camas_enemigas: this.camasEnemigas().length,
      camas_rotas: this.camasRotas, situacion: this.situacion()
    }
  }
}

// precio de referencia para decidir si merece la pena ir a la tienda (el de verdad se lee de la descripción)
const PRECIO_ORIENTATIVO = {
  lana: [4, 'hierro'], piedra_end: [24, 'hierro'], espada_piedra: [10, 'hierro'], espada_hierro: [7, 'oro'], espada_diamante: [4, 'esmeraldas'],
  malla: [24, 'hierro'], armadura_hierro: [12, 'oro'], armadura_diamante: [6, 'esmeraldas'], tijeras: [20, 'hierro'], pico: [10, 'hierro'],
  manzana: [3, 'oro'], bola: [40, 'hierro'], perla: [4, 'esmeraldas'], arco: [12, 'oro'], flechas: [2, 'oro']
}

module.exports = Bedwars
