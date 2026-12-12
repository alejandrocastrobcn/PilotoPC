'use strict'
// Cliente RCON mínimo para las pruebas: const r = await rcon(25590); await r('give X stone 64'); r.cerrar()
const net = require('net')
module.exports = function rcon (puerto, clave = 'pruebas') {
  return new Promise((resolve, reject) => {
    const s = net.connect(puerto, '127.0.0.1')
    let buf = Buffer.alloc(0); let id = 0; const pend = new Map()
    const enviar = (tipo, cuerpo) => new Promise((res) => {
      const n = ++id; const b = Buffer.from(cuerpo, 'utf8')
      const p = Buffer.alloc(14 + b.length)
      p.writeInt32LE(10 + b.length, 0); p.writeInt32LE(n, 4); p.writeInt32LE(tipo, 8); b.copy(p, 12)
      pend.set(n, res); s.write(p)
    })
    s.on('data', (d) => {
      buf = Buffer.concat([buf, d])
      while (buf.length >= 4) {
        const len = buf.readInt32LE(0)
        if (buf.length < len + 4) break
        const n = buf.readInt32LE(4); const txt = buf.slice(12, len + 2).toString('utf8').replace(/§./g, '')
        buf = buf.slice(len + 4)
        const r = pend.get(n); if (r) { pend.delete(n); r(txt) }
        if (n === -1) reject(new Error('rcon: clave'))
      }
    })
    s.on('error', reject)
    s.on('connect', async () => {
      await enviar(3, clave)
      const f = (cmd) => enviar(2, cmd)
      f.cerrar = () => s.end()
      resolve(f)
    })
  })
}
