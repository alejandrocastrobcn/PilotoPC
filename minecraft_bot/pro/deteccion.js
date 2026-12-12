'use strict'
// ¿Dónde está el bot y qué pasa? lobby · espera (sala o jaula) · partida · muerto (va a reaparecer) ·
// espectador (eliminado) · fin. ¿Bedwars o Skywars? ¿De qué equipo es? Lo saca del chat, los títulos, el
// marcador lateral, los equipos del tablist y lo que tiene alrededor.
const { texto, norm, evento } = require('./util')
const { P, JUEGOS } = require('./servidores')

const COLORES = {
  red: ['red', 'rojo'], blue: ['blue', 'azul'], green: ['green', 'verde', 'lime'], yellow: ['yellow', 'amarillo'],
  aqua: ['aqua', 'celeste', 'cyan', 'cian'], white: ['white', 'blanco'], pink: ['pink', 'rosa'], gray: ['gray', 'grey', 'gris']
}
const LANA = { red: 14, blue: 11, green: 5, yellow: 4, aqua: 3, white: 0, pink: 6, gray: 7 }

function colorDe (t) {
  const n = norm(t)
  for (const [c, nombres] of Object.entries(COLORES)) if (nombres.some((x) => new RegExp('\\b' + x + '\\b').test(n))) return c
  return null
}

class Detector {
  constructor (bot, diario) {
    this.bot = bot
    this.diario = diario
    this.reiniciar()
    this.fase = 'lobby'
    this.desconocidos = new Set()
    bot.on('messagestr', (m, pos) => this.mensaje(m, pos))
    bot.on('title', (t, tipo) => this.titulo(texto(t), tipo))
    bot.on('scoreboardTitleChanged', () => this.marcador())
    bot.on('scoreUpdated', () => this.marcador())
    bot.on('scoreboardCreated', () => this.marcador())
    bot.on('respawn', () => this.cambioMundo())
    bot.on('game', () => this.modoJuego())
    this.vigilar = setInterval(() => this.marcador(), 1000)
  }

  reiniciar () {
    this.juego = null
    this.equipo = null          // { color, nombre }
    this.camaViva = true
    this.resultado = null
    this.stats = { kills: 0, finales: 0, camas: 0, muertes: 0 }
    this.inicio = 0
    this.lineas = []
    this.camasRivales = {}      // color -> viva
    this.jugadoresVivos = null
  }

  cambiar (fase, motivo) {
    if (this.fase === fase) return
    const antes = this.fase
    this.fase = fase
    if (fase === 'espera') { this.esperaDesde = Date.now(); this.vistoEsperando = false }
    evento('fase', { fase, antes, motivo, juego: this.juego })
    this.bot.emit('pro:fase', fase, antes, motivo)
  }

  // ------------------------------------------------------------------ chat ---
  mensaje (crudo, pos) {
    if (pos === 'game_info') return   // barra de acción
    const t = texto(crudo)
    if (!t) return
    const n = norm(t)
    const yo = norm(this.bot.username)
    // charla de jugadores → para la conversación
    const ch = this.charla(t)
    if (ch) { evento('chat', ch); this.bot.emit('pro:chat', ch); return }
    let reconocido = true
    if (P.invitacionParty.test(n)) {
      const m = t.match(/(\w{3,16}) (?:has invited you|te ha invitado)/i) || t.match(/de (\w{3,16})/)
      evento('party', { lider: m ? m[1] : null }); this.bot.emit('pro:party', m ? m[1] : null)
    } else if (P.registro.test(n) || P.login.test(n)) {
      this.bot.emit('pro:auth', P.registro.test(n) ? 'registro' : 'login')
    } else if (P.inicioBedwars.test(n)) {
      this.juego = 'bedwars'; this.empezar('mensaje de inicio')
    } else if (P.inicioSkywars.test(n)) {
      this.juego = 'skywars'; this.empezar('mensaje de inicio')
    } else if (P.camaRota.test(n)) {
      const c = colorDe(t.split(/>|destroyed by|destruida por/i)[0] + ' ' + (t.match(/(?:equipo|team|)\s*(\w+)\s*(?:bed|cama)/i) || [''])[0])
      const mia = this.equipo && c === this.equipo.color
      const porMi = n.includes(yo) && !mia
      if (c) this.camasRivales[c] = false
      if (mia) this.camaViva = false
      if (porMi) this.stats.camas++
      evento('cama', { color: c, mia, por_mi: porMi, texto: t })
    } else if (P.finalKill.test(n) || / by | por /.test(n) && /killed|asesinado|knocked|empujado|slain|matado|vacio|void/.test(n)) {
      const victima = n.split(/ was | fue | se /)[0].trim()
      const porMi = n.includes(' ' + yo) && victima !== yo
      const final_ = P.finalKill.test(n)
      if (porMi) { this.stats.kills++; if (final_) this.stats.finales++ }
      if (victima === yo) { this.stats.muertes++ }
      evento('muerte', { victima, por_mi: porMi, yo: victima === yo, final: final_, texto: t })
    } else if (/fell into the void|cayo al vacio|died\.|murio\./.test(n)) {
      if (n.startsWith(yo + ' ')) this.stats.muertes++
      evento('muerte', { victima: n.split(' ')[0], yo: n.startsWith(yo + ' '), final: P.finalKill.test(n), texto: t })
    } else if (P.reaparecido.test(n)) {
      if (this.fase === 'muerto') this.cambiar('partida', 'reaparecido')
    } else if (/you are now a spectator|ahora eres espectador/.test(n)) {
      this.cambiar('espectador', 'mensaje')
    } else if (P.enviando.test(n) || P.cuentaAtras.test(n)) {
      if (this.fase === 'lobby' || this.fase === 'fin') { this.reiniciar(); this.cambiar('espera', 'cola') }
    } else if (P.eliminadoEquipo.test(n)) {
      const c = colorDe(t.replace(/team eliminated|equipo eliminado|>/gi, ''))
      if (c) this.camasRivales[c] = false
      evento('equipo_eliminado', { color: c })
    } else if (P.relleno.test(n)) {
      evento('relleno', {})
    } else reconocido = P.compra.test(n) || P.sinDinero.test(n) || P.faltanJugadores.test(n) || P.logueado.test(n) || P.soloColocados.test(n) ||
      P.tuCama.test(n) || P.aquiNo.test(n) || P.reapareces.test(n) || /^[-=▬ ]+$/.test(t) || t.length < 3
    if (!reconocido && !this.desconocidos.has(n) && this.desconocidos.size < 400) {
      this.desconocidos.add(n)
      if (this.diario) this.diario.desconocido('chat', t)
    }
    this.bot.emit('pro:mensaje', t, n)
  }

  /** «Nombre: hola», «<Nombre> hola», «[RED] Nombre: hola», «[EQUIPO] [ROJO] Nombre: hola» */
  charla (t) {
    const m = t.match(/^(?:\[[^\]]{1,20}\]\s*|[✫✪⚝★☆]\S*\s*)*<?([A-Za-z0-9_]{3,16})>?\s*(?:[:»>]|\s-)\s*(.+)$/)
    if (!m) return null
    const de = m[1]
    if (!this.bot.players[de] && de !== this.bot.username) return null
    if (de === this.bot.username) return null
    return { de, texto: m[2].trim(), equipo: /^\[(?:team|equipo)\]/i.test(t) }
  }

  // --------------------------------------------------------------- títulos ---
  titulo (t, tipo) {
    if (!t) return
    const n = norm(t)
    evento('titulo', { texto: t, clase: tipo })
    if (P.victoria.test(n) && !/defeat/.test(n)) this.terminar('victoria')
    else if (P.empate.test(n)) this.terminar('empate')
    else if (/game over|fin de la partida|perdiste|has perdido|defeat|you lost/.test(n)) this.terminar('derrota')
    else if (P.muerto.test(n)) {
      if (this.fase === 'partida') this.cambiar(this.camaViva || this.juego !== 'bedwars' ? 'muerto' : 'espectador', 'título')
      if (this.juego === 'skywars') this.cambiar('espectador', 'muerto en skywars')
    } else if (P.reapareces.test(n)) {
      if (this.fase === 'partida') this.cambiar('muerto', 'subtítulo')
    } else if (P.camaPropiaTitulo.test(n)) {
      this.camaViva = false
      evento('cama', { mia: true, color: this.equipo && this.equipo.color })
    } else if (P.noReapareces.test(n)) {
      this.camaViva = false
    } else if (/respawned|reaparecido/.test(n)) {
      if (this.fase === 'muerto') this.cambiar('partida', 'reaparecido')
    } else if (/fight|a luchar|lucha|go!|ya!/.test(n) && this.fase === 'espera') {
      this.empezar('título de inicio')
    }
  }

  empezar (motivo) {
    if (this.fase === 'partida') return
    this.inicio = Date.now()
    this.resultado = null
    this.cambiar('partida', motivo)
    setTimeout(() => this.buscarEquipo(), 500)
  }

  terminar (res) {
    if (this.fase === 'fin' || this.fase === 'lobby') return
    // una derrota en el título de otro no cuenta si aún jugamos: solo si estamos eliminados o fue para todos
    this.resultado = res
    this.cambiar('fin', res)
    evento('resultado', { resultado: res, juego: this.juego, stats: this.stats, duracion: Math.round((Date.now() - this.inicio) / 1000) })
  }

  // ------------------------------------------------------------- marcador ---
  marcador () {
    const sb = this.bot.scoreboard && this.bot.scoreboard.sidebar
    if (!sb) return
    const titulo = norm(texto(sb.title))
    const lineas = (sb.items || []).slice().sort((a, b) => b.value - a.value).map((i) => texto(i.displayName || i.name))
    this.lineas = lineas
    const todo = norm(lineas.join(' | '))
    let juego = null
    for (const [j, re] of Object.entries(JUEGOS)) if (re.test(titulo) || re.test(todo.slice(0, 40))) juego = j
    if (juego && !this.juego) this.juego = juego
    const esperando = /waiting|esperando|starting in|empieza en|comienza en|players: \d+\/\d+|jugadores: \d+\/\d+/.test(todo)
    const enBedwars = lineas.filter((l) => /[✔✓✘✗]\s*(you|tu)?$|:\s*\d+\s*(you|tu)?$/.test(norm(l)) && colorDe(l)).length >= 2
    const enSkywars = /players left|jugadores restantes|jugadores vivos|vivos:/.test(todo)
    if (esperando && (this.fase === 'lobby' || this.fase === 'fin')) { this.reiniciar(); this.juego = juego; this.cambiar('espera', 'marcador') }
    if (this.fase === 'espera' && esperando) this.vistoEsperando = true
    // empezar por el marcador solo si ya vimos el de la sala de espera (al cambiar de sala queda un momento el viejo)
    if ((enBedwars || enSkywars) && !esperando && this.fase === 'espera' && (this.vistoEsperando || Date.now() - this.esperaDesde > 15000)) {
      this.juego = enBedwars ? 'bedwars' : 'skywars'
      this.empezar('marcador')
    }
    if (enBedwars) {
      for (const l of lineas) {
        const c = colorDe(l)
        if (!c) continue
        const nl = norm(l)
        const viva = /[✔✓]/.test(l)
        if (/\b(you|tu)$/.test(nl)) {
          this.equipo = this.equipo || { color: c, nombre: l.split(':')[0].replace(/^\S\s/, '').trim() }
          this.camaViva = viva
        } else this.camasRivales[c] = viva
      }
    }
    if (enSkywars) {
      const m = todo.match(/(?:players left|jugadores restantes|jugadores vivos|vivos):?\s*(\d+)/)
      if (m) this.jugadoresVivos = Number(m[1])
    }
    // vuelta al lobby: un marcador que no es de partida ni de espera (no vale uno vacío: pasa al cambiar de sala)
    // durante 3 s, o tener otra vez el selector de juegos en la mano
    const deLobby = lineas.length > 0 && !esperando && !enBedwars && !enSkywars
    if ((this.fase === 'fin' || this.fase === 'espectador') && deLobby) {
      if (!this.lobbyDesde) this.lobbyDesde = Date.now()
      if (Date.now() - this.lobbyDesde > 3000) this.cambiar('lobby', 'marcador')
    } else this.lobbyDesde = 0
  }

  /** ¿Tiene en la barra el selector de juegos (y nada de partida)? Lo llama el bucle cuando duda. */
  enLobbyPorObjetos () {
    const { nombreItem } = require('./menus')
    const items = this.bot.inventory.slots.slice(36, 45).filter(Boolean)
    return items.some((i) => P.selector.test(norm(nombreItem(i)))) && !items.some((i) => /sword|espada|_axe|pickaxe/.test(i.name))
  }

  buscarEquipo () {
    if (this.equipo) return this.equipo
    const bot = this.bot
    // 1) equipo del tablist / nombre
    const eq = bot.teamMap && bot.teamMap[bot.username]
    if (eq) {
      const c = colorDe(texto(eq.prefix) + ' ' + texto(eq.displayName) + ' ' + (eq.team || '')) || colorPorCodigo(eq.prefix)
      if (c) this.equipo = { color: c, nombre: texto(eq.prefix).trim() || c }
    }
    // 2) color de la armadura de cuero
    if (!this.equipo) {
      const pecho = bot.inventory.slots[6]
      const c = pecho && pecho.nbt && pecho.nbt.value && pecho.nbt.value.display && pecho.nbt.value.display.value.color
      if (c) this.equipo = { color: colorRGB(c.value), nombre: '' }
    }
    if (this.equipo) evento('equipo', { color: this.equipo.color })
    return this.equipo
  }

  cambioMundo () {
    if (this.fase === 'fin') this.cambiar('lobby', 'cambio de mundo')
  }

  modoJuego () {
    const gm = this.bot.game && this.bot.game.gameMode
    if (gm === 'spectator' && this.fase === 'partida') this.cambiar(this.juego === 'bedwars' && this.camaViva ? 'muerto' : 'espectador', 'modo espectador')
  }

  resumen () {
    return {
      fase: this.fase,
      juego: this.juego,
      equipo: this.equipo,
      cama_viva: this.camaViva,
      camas_rivales: this.camasRivales,
      jugadores_vivos: this.jugadoresVivos,
      stats: this.stats,
      resultado: this.resultado,
      segundos: this.inicio ? Math.round((Date.now() - this.inicio) / 1000) : 0,
      marcador: this.lineas
    }
  }

  cerrar () { clearInterval(this.vigilar) }
}

function colorPorCodigo (prefix) {
  const m = String(prefix || '').match(/§([0-9a-f])/i) || String(JSON.stringify(prefix || '')).match(/"color":"(\w+)"/)
  if (!m) return null
  const k = m[1].toLowerCase()
  const mapa = { c: 'red', 4: 'red', 9: 'blue', 1: 'blue', a: 'green', 2: 'green', e: 'yellow', 6: 'yellow', b: 'aqua', 3: 'aqua', f: 'white', d: 'pink', 5: 'pink', 7: 'gray', 8: 'gray' }
  return mapa[k] || colorDe(k)
}

function colorRGB (n) {
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255
  const tabla = { red: [176, 46, 38], blue: [60, 68, 170], green: [128, 199, 31], yellow: [254, 216, 61], aqua: [58, 179, 218], white: [249, 255, 254], pink: [243, 139, 170], gray: [71, 79, 82] }
  let mejor = null, dm = Infinity
  for (const [c, v] of Object.entries(tabla)) {
    const d = (v[0] - r) ** 2 + (v[1] - g) ** 2 + (v[2] - b) ** 2
    if (d < dm) { dm = d; mejor = c }
  }
  return mejor
}

module.exports = { Detector, colorDe, LANA }
