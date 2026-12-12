'use strict'
// Diario: lo que pasa en cada partida (para aprender y para afinar el bot) y lo que el bot no ha entendido.
const fs = require('fs')
const path = require('path')

class Diario {
  constructor (carpeta) {
    this.carpeta = carpeta
    this.partida = null
    try { fs.mkdirSync(path.join(carpeta, 'partidas'), { recursive: true }) } catch (e) {}
  }

  empezar (info) {
    this.partida = { inicio: new Date().toISOString(), ...info, eventos: [], decisiones: [] }
  }

  apuntar (tipo, datos = {}) {
    if (!this.partida) return
    const e = { s: Math.round((Date.now() - Date.parse(this.partida.inicio)) / 1000), tipo, ...datos }
    this.partida.eventos.push(e)
    if (this.partida.eventos.length > 3000) this.partida.eventos.splice(0, 500)
  }

  decision (que, porque) {
    if (!this.partida) return
    const d = { s: Math.round((Date.now() - Date.parse(this.partida.inicio)) / 1000), que, porque }
    const ult = this.partida.decisiones[this.partida.decisiones.length - 1]
    if (ult && ult.que === que) return
    this.partida.decisiones.push(d)
  }

  terminar (resultado) {
    if (!this.partida) return null
    const p = { ...this.partida, fin: new Date().toISOString(), ...resultado }
    this.partida = null
    const nombre = p.inicio.replace(/[:.]/g, '-').slice(0, 19) + '_' + (p.juego || 'partida') + '.json'
    try { fs.writeFileSync(path.join(this.carpeta, 'partidas', nombre), JSON.stringify(p)) } catch (e) {}
    return p
  }

  desconocido (donde, texto) {
    try {
      fs.appendFileSync(path.join(this.carpeta, 'desconocidos.jsonl'),
        JSON.stringify({ t: new Date().toISOString(), donde, texto: String(texto).slice(0, 300) }) + '\n')
    } catch (e) {}
  }
}

module.exports = { Diario }
