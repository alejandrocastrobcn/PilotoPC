'use strict'
// Conexión al servidor: cuenta Microsoft (código en microsoft.com/link) o no premium, reconexión con espera
// creciente, y qué hacer si le echan (si es un ban, no insiste).
const mineflayer = require('mineflayer')
const { pathfinder } = require('mineflayer-pathfinder')
const { texto, norm, evento, log } = require('./util')
const { P } = require('./servidores')
const arreglarChunksVacios = require('./mundo')

function crear (cfg, perfil) {
  const opciones = {
    host: perfil.host,
    port: Number(perfil.puerto) || 25565,
    username: cfg.usuario || 'PilotoBot',
    auth: perfil.auth === 'microsoft' ? 'microsoft' : 'offline',
    checkTimeoutInterval: 60000,
    hideErrors: true,
    viewDistance: 'short'
  }
  if (perfil.version && perfil.version !== 'auto') opciones.version = perfil.version
  if (opciones.auth === 'microsoft') {
    opciones.profilesFolder = cfg.carpeta_auth
    opciones.onMsaCode = (d) => {
      log(`Inicio de sesión de Microsoft: abre ${d.verification_uri} y escribe el código ${d.user_code}`)
      evento('codigo_microsoft', { url: d.verification_uri, codigo: d.user_code, caduca: d.expires_in })
    }
  }
  log(`Conectando a ${perfil.nombre} (${opciones.host}:${opciones.port}) como ${opciones.username}…`)
  const bot = mineflayer.createBot(opciones)
  arreglarChunksVacios(bot)
  bot.loadPlugin(pathfinder)
  return bot
}

/** ¿Por qué le han echado? → { tipo: 'ban'|'bot'|'lleno'|'otro', texto } */
function motivoExpulsion (r) {
  const t = texto(r)
  const n = norm(t)
  if (P.expulsadoBan.test(n)) return { tipo: 'ban', texto: t }
  if (P.expulsadoBot.test(n)) return { tipo: 'bot', texto: t }
  if (/full|lleno|whitelist|lista blanca|maintenance|mantenimiento/.test(n)) return { tipo: 'lleno', texto: t }
  if (/already (?:connected|logged)|ya (?:esta|estas) conectado|logged in from another/.test(n)) return { tipo: 'duplicado', texto: t }
  return { tipo: 'otro', texto: t }
}

module.exports = { crear, motivoExpulsion }
