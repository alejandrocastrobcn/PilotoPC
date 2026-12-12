#!/bin/bash
# Campo de pruebas del bot: servidor Paper 1.8.8 real + plugin ArenaPrueba (Bedwars y Skywars).
# Uso: montar.sh CARPETA PUERTO [en|es] [opciones -D extra...]
#   RCON en PUERTO+10 (clave «pruebas») para las pruebas: give, tp, arena centro/donde/vida/empujar/plataforma/bloque
#   en = mensajes y menús estilo Hypixel; es = estilo Universocraft (añade -Darena.auth=true para /register /login)
# Necesita Java 8 (apt install openjdk-8-jdk-headless) y acceso a fill.papermc.io y piston-data.mojang.com.
set -e
D="$1"; PUERTO="${2:-25580}"; IDIOMA="${3:-en}"; shift 3 || true
J8=/usr/lib/jvm/java-8-openjdk-amd64/bin
AQUI="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$D/plugins" "$D/cache"
cd "$D"
if [ ! -f paper.jar ]; then
  url=$(curl -s -m 30 https://fill.papermc.io/v3/projects/paper/versions/1.8.8/builds/latest | python3 -c "import sys,json; print(json.load(sys.stdin)['downloads']['server:default']['url'])")
  curl -s -m 300 -o paper.jar "$url"
fi
if [ ! -f cache/mojang_1.8.8.jar ]; then   # la dirección antigua de Mojang ya no se usa: la nueva sirve el mismo archivo
  curl -s -m 120 -o cache/mojang_1.8.8.jar https://piston-data.mojang.com/v1/objects/5fafba3f58c40dc51b5c3ca72a98f62dfdae1db7/server.jar
fi
unzip -p paper.jar patch.properties | sed 's#launcher.mojang.com#piston-data.mojang.com#' > paperclip.properties
if [ ! -f cache/patched_1.8.8.jar ]; then   # primera vez: que Paper prepare su jar y pare
  echo stop | timeout 120 $J8/java -jar paper.jar nogui > /dev/null 2>&1 || true
fi
# plugin
rm -rf build && mkdir -p build
$J8/javac -nowarn -encoding UTF-8 -source 8 -target 8 -cp cache/patched_1.8.8.jar -d build "$AQUI"/arena/src/arena/*.java 2>&1 | grep -v "^Note:\|^Picked up" || true
cp "$AQUI"/arena/src/plugin.yml build/
(cd build && $J8/jar cf ../plugins/ArenaPrueba.jar .)
echo "eula=true" > eula.txt
cat > server.properties <<PROP
online-mode=false
server-port=$PUERTO
level-type=FLAT
generator-settings=3;minecraft:bedrock,2*minecraft:dirt,minecraft:grass;1;
generate-structures=false
spawn-monsters=false
spawn-animals=false
spawn-npcs=false
spawn-protection=0
view-distance=8
motd=Campo de pruebas PilotoPC ($IDIOMA)
max-players=40
gamemode=2
difficulty=1
allow-nether=false
pvp=true
enable-rcon=true
rcon.port=$((PUERTO + 10))
rcon.password=pruebas
PROP
sed -i 's/connection-throttle: 4000/connection-throttle: 0/' bukkit.yml 2>/dev/null || true
nohup $J8/java -Xmx2G -Darena.idioma="$IDIOMA" "$@" -jar paper.jar nogui < /dev/null > servidor.log 2>&1 &
echo $! > servidor.pid
for i in $(seq 1 120); do grep -q "Done (" servidor.log 2>/dev/null && break; sleep 0.5; done
grep -E "Done \(|ArenaPrueba lista|Error|Exception" servidor.log | head -5
