'use strict'
// Perfiles de servidor y cómo se dice cada cosa en ellos. Lo que no se sabe seguro se reconoce por patrones
// en inglés y español; lo que no se reconoce se apunta en el diario para ajustarlo.

const PERFILES = {
  hypixel: {
    nombre: 'Hypixel',
    host: 'mc.hypixel.net',
    puerto: 25565,
    version: '1.8.9',
    auth: 'microsoft',
    idioma: 'en',
    registro: false,
    // /play de Hypixel; si un comando no existe, se usa el menú del lobby
    comandos: {
      bedwars: { solo: '/play bedwars_eight_one', dobles: '/play bedwars_eight_two', trios: '/play bedwars_four_three', cuartetos: '/play bedwars_four_four' },
      skywars: { solo: '/play solo_normal', solo_insane: '/play solo_insane', dobles: '/play teams_normal', dobles_insane: '/play teams_insane', trios: '/play teams_normal', cuartetos: '/play teams_normal' }
    },
    lobby: '/lobby',
    party: '/party accept {lider}'
  },
  universocraft: {
    nombre: 'Universocraft',
    host: 'mc.universocraft.com',
    puerto: 25565,
    version: '1.8.9',
    auth: 'offline',
    idioma: 'es',
    registro: true,
    comandos: null,   // se entra con el selector de juegos / NPC del lobby
    lobby: '/lobby',
    party: '/party accept {lider}'
  },
  propio: {
    nombre: 'Servidor propio',
    host: 'localhost',
    puerto: 25565,
    version: 'auto',
    auth: 'offline',
    idioma: 'es',
    registro: false,
    comandos: null,
    lobby: '/lobby',
    party: '/party accept {lider}'
  }
}

// Modos: nombres posibles en los menús (sin tildes, en minúsculas)
const MODOS = {
  solo: /\bsolo\b|\bsolos?\b|1v1v1|eight.?one|individual/,
  dobles: /doubles|dobles|duos?\b|dúos|parejas|2v2v2|teams?\b|equipos?/,
  trios: /trios?|tríos|3v3v3|threes|triples/,
  cuartetos: /cuartetos?|4v4v4|fours|squads?|escuadras?/
}
const JUEGOS = {
  bedwars: /bed ?wars|camas/,
  skywars: /sky ?wars/
}

// Lo que dicen los servidores (inglés y español). Se compara con el texto sin colores ni tildes.
const P = {
  registro: /\/register|\/reg |registrate|registrarte|please register/,
  login: /\/login|\/l <|inicia sesion|iniciar sesion|please log ?in|log ?in with/,
  logueado: /successfully (logged|registered)|has iniciado sesion|te has registrado|logueado|login correcto|sesion iniciada|bienvenido/,
  claveMal: /wrong password|contrasena incorrecta|clave incorrecta/,
  invitacionParty: /(\w{3,16}) has invited you to join (?:their|his|her|the) party|(\w{3,16}) te ha invitado a (?:su|la) party|invitacion de party de (\w{3,16})/,
  enviando: /sending you to|enviandote a|conectando a|te has unido a la partida|has joined \(|se ha unido \(/,
  cuentaAtras: /starts? in|empieza en|comienza en|la partida empieza|cages open in|jaulas se abren/,
  faltanJugadores: /enough players|suficientes jugadores/,
  inicioBedwars: /protect your bed|protege tu cama|defiende tu cama|destroy the enemy beds|destruye las camas/,
  inicioSkywars: /eliminate every other player|elimina al resto|gather resources|consigue recursos|cages (?:have )?opened|jaulas (?:se han )?abierto/,
  camaRota: /bed destruction|cama destruida|bed (?:was )?destroyed|cama .*(?:fue|ha sido) destruida|destroyed .* bed/,
  camaPropiaTitulo: /bed destroyed|cama destruida/,
  noReapareces: /no longer respawn|ya no reaparecer/,
  muerto: /you died|has muerto|moriste|has sido asesinado/,
  reapareces: /respawn in|reaparecer(?:a|as) en/,
  reaparecido: /respawned|has reaparecido/,
  finalKill: /final kill|asesinato final|kill final|eliminacion final/,
  victoria: /victory|victoria|ganaste|has ganado|you won|winner.*you/,
  derrota: /game over|fin de la partida|perdiste|has perdido|defeat|you lost|eliminated|eliminado|you are now a spectator|ahora eres espectador/,
  empate: /\bdraw\b|empate/,
  eliminadoEquipo: /team eliminated|equipo eliminado/,
  compra: /you purchased|has comprado|compraste/,
  sinDinero: /don'?t have enough|no tienes suficiente|te faltan/,
  soloColocados: /only break blocks placed|solo puedes romper bloques/,
  tuCama: /can'?t destroy your own bed|no puedes romper tu propia cama/,
  aquiNo: /can'?t place blocks here|no puedes colocar/,
  relleno: /refilled|rellenado|recargado/,
  tienda: /item shop|tienda|shop|comprar/,
  mejoras: /upgrades|mejoras|team upgrade/,
  jugarOtra: /play again|jugar de nuevo|jugar otra|volver a jugar|nueva partida/,
  volverLobby: /return to lobby|volver al lobby|salir/,
  selector: /game menu|selector|juegos|modalidades|navigator|menu|modos/,
  expulsadoBan: /banned|baneado|ban |suspended|suspendid|blacklist/,
  expulsadoBot: /bot|cheat|hack|trampa|watchdog|anticheat|flying|unfair/,
  limbo: /limbo|afk|you are afk|estas afk/
}

function perfil (cfg) {
  const base = PERFILES[cfg.servidor] || PERFILES.propio
  const p = { ...base, comandos: base.comandos }
  if (cfg.servidor === 'propio' || !PERFILES[cfg.servidor]) {
    if (cfg.host) p.host = cfg.host
    if (cfg.puerto) p.puerto = Number(cfg.puerto)
    if (cfg.version) p.version = cfg.version
    if (cfg.registro != null) p.registro = !!cfg.registro
    if (cfg.comando_bedwars || cfg.comando_skywars) {
      p.comandos = { bedwars: {}, skywars: {} }
      for (const m of ['solo', 'dobles', 'trios', 'cuartetos']) {
        if (cfg.comando_bedwars) p.comandos.bedwars[m] = cfg.comando_bedwars.replace('{modo}', m)
        if (cfg.comando_skywars) p.comandos.skywars[m] = cfg.comando_skywars.replace('{modo}', m)
      }
    }
  }
  if (cfg.auth) p.auth = cfg.auth
  if (cfg.host_prueba) {   // pruebas: el perfil de un servidor grande, pero contra el campo de pruebas
    p.host = cfg.host_prueba
    p.puerto = Number(cfg.puerto_prueba || 25565)
    p.auth = 'offline'
  }
  return p
}

module.exports = { PERFILES, MODOS, JUEGOS, P, perfil }
