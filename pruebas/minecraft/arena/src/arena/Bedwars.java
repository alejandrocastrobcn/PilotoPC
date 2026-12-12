package arena;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.block.Block;
import org.bukkit.block.BlockFace;
import org.bukkit.enchantments.Enchantment;
import org.bukkit.entity.ArmorStand;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Item;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;
import org.bukkit.util.Vector;

/** Bedwars de prueba: islas en círculo, camas, generadores, tienda y mejoras (al estilo Hypixel/Universocraft). */
final class Bedwars extends Partida {
    static final int R = 42, MIN_Y = 40, MAX_Y = 96;
    final Set<Long> colocados = new HashSet<>();
    final List<Location> diamantes = new ArrayList<>(), esmeraldas = new ArrayList<>();
    final List<ArmorStand> holosDiamante = new ArrayList<>(), holosEsmeralda = new ArrayList<>();
    int tierDiam = 1, tierEsm = 1, sigDiam, sigEsm;
    final java.util.Map<UUID, Integer> armadura = new java.util.HashMap<>();   // 0 cuero, 1 malla, 2 hierro, 3 diamante
    final java.util.Map<UUID, Integer> pico = new java.util.HashMap<>(), hacha = new java.util.HashMap<>();
    final Set<UUID> tijeras = new HashSet<>();

    Bedwars(Arena a, int id, String modo, int nEquipos, int tam) {
        super(a, id, modo, nEquipos, tam);
    }

    @Override boolean esBedwars() { return true; }

    @Override String titulo() { return T.bwTitulo(); }

    static long clave(Block b) { return ((long) b.getX() & 0x3FFFFFF) << 38 | ((long) b.getY() & 0xFFF) << 26 | ((long) b.getZ() & 0x3FFFFFF); }

    @Override
    void construir() {
        // sala de espera (cristal, muy arriba)
        U.llenar(w, ox - 6, 100, -6, ox + 6, 100, 6, Material.STAINED_GLASS, 0);
        for (int i = -6; i <= 6; i++) {
            U.llenar(w, ox + i, 101, -6, ox + i, 103, -6, Material.STAINED_GLASS, 0);
            U.llenar(w, ox + i, 101, 6, ox + i, 103, 6, Material.STAINED_GLASS, 0);
            U.llenar(w, ox - 6, 101, i, ox - 6, 103, i, Material.STAINED_GLASS, 0);
            U.llenar(w, ox + 6, 101, i, ox + 6, 103, i, Material.STAINED_GLASS, 0);
        }
        // centro con 2 generadores de esmeralda
        U.llenar(w, ox - 5, Y, -5, ox + 5, Y, 5, Material.STONE, 0);
        U.llenar(w, ox - 3, Y - 1, -3, ox + 3, Y - 1, 3, Material.STONE, 0);
        for (int s : new int[]{-2, 2}) {
            U.poner(w.getBlockAt(ox + s, Y, s), Material.EMERALD_BLOCK, 0);
            Location g = new Location(w, ox + s + 0.5, Y + 1, s + 0.5);
            esmeraldas.add(g);
            holosEsmeralda.add(U.holo(g.clone().add(0, 2.2, 0), "§2§lEmerald"));
            holosEsmeralda.add(U.holo(g.clone().add(0, 1.9, 0), ""));
        }
        // 4 islas de diamante entre los equipos
        for (int k = 0; k < 4; k++) {
            double ang = Math.toRadians(45 + 90 * k + (nEquipos > 4 ? 22.5 : 0));
            int cx = ox + (int) Math.round(Math.sin(ang) * 22), cz = (int) Math.round(Math.cos(ang) * 22);
            U.llenar(w, cx - 2, Y, cz - 2, cx + 2, Y, cz + 2, Material.STONE, 0);
            U.poner(w.getBlockAt(cx, Y, cz), Material.DIAMOND_BLOCK, 0);
            Location g = new Location(w, cx + 0.5, Y + 1, cz + 0.5);
            diamantes.add(g);
            holosDiamante.add(U.holo(g.clone().add(0, 2.2, 0), "§b§lDiamond"));
            holosDiamante.add(U.holo(g.clone().add(0, 1.9, 0), ""));
        }
        // islas de los equipos
        for (Equipo e : equipos) {
            double ang = Math.toRadians(360.0 * e.n / nEquipos);
            double sx = Math.sin(ang), sz = Math.cos(ang);
            int cx = ox + (int) Math.round(sx * R), cz = (int) Math.round(sz * R);
            // eje dominante «hacia fuera»
            int outX = Math.abs(sx) >= Math.abs(sz) ? (int) Math.signum(sx) : 0, outZ = outX == 0 ? (int) Math.signum(sz) : 0;
            int perX = -outZ, perZ = outX;
            U.llenar(w, cx - 4, Y, cz - 4, cx + 4, Y, cz + 4, Material.STAINED_CLAY, e.lana);
            U.llenar(w, cx - 3, Y - 1, cz - 3, cx + 3, Y - 1, cz + 3, Material.ENDER_STONE, 0);
            // cama hacia el centro (delante), generador detrás
            Location pie = new Location(w, cx - outX * 3, Y + 1, cz - outZ * 3);
            BlockFace haciaFuera = outX > 0 ? BlockFace.EAST : outX < 0 ? BlockFace.WEST : outZ > 0 ? BlockFace.SOUTH : BlockFace.NORTH;
            e.camaBloques = U.cama(pie, haciaFuera.getOppositeFace());
            e.camaPie = pie;
            e.gen = new Location(w, cx + outX * 3 + 0.5, Y + 1, cz + outZ * 3 + 0.5);
            U.poner(w.getBlockAt(cx + outX * 3, Y, cz + outZ * 3), Material.IRON_BLOCK, 0);
            e.spawn = new Location(w, cx + outX * 1 + 0.5, Y + 1, cz + outZ * 1 + 0.5);
            e.spawn.setYaw(U.yawHacia(e.spawn, new Location(w, ox, Y, 0)));
            // tienda y mejoras a los lados
            Location tienda = new Location(w, cx + perX * 3 + outX * 2 + 0.5, Y + 1, cz + perZ * 3 + outZ * 2 + 0.5);
            Location mejoras = new Location(w, cx - perX * 3 + outX * 2 + 0.5, Y + 1, cz - perZ * 3 + outZ * 2 + 0.5);
            tienda.setYaw(U.yawHacia(tienda, e.spawn));
            mejoras.setYaw(U.yawHacia(mejoras, e.spawn));
            if (Arena.ES) {
                U.npc(tienda, T.tiendaHolo(), true);
                U.npc(mejoras, T.mejorasHolo(), true);
            } else {
                U.npc(tienda, null, false, T.tiendaHolo(), T.clicDerecho());
                U.npc(mejoras, null, false, T.mejorasHolo(), T.clicDerecho());
            }
        }
        sigDiam = esc(30);
        sigEsm = esc(60);
    }

    static int esc(int s) { return Math.max(3, (int) Math.round(s * Arena.ESCALA)); }

    @Override
    Location esperaDe(Player p) { return new Location(w, ox + 0.5, 101, 0.5); }

    @Override
    void alEmpezar() {
        for (Equipo e : equipos) {
            if (e.miembros.isEmpty()) {   // islas sin nadie: sin cama
                for (Block b : e.camaBloques) U.poner(b, Material.AIR, 0);
            }
        }
        for (Player p : online()) {
            armadura.put(p.getUniqueId(), 0);
            p.setGameMode(GameMode.SURVIVAL);
            U.limpiarJugador(p);
            Equipo e = equipoDe.get(p.getUniqueId());
            p.teleport(e.spawn);
            kit(p);
            for (String l : T.bwInicio().split("\n")) p.sendMessage(l);
        }
    }

    @Override
    void kit(Player p) {
        Equipo e = equipoDe.get(p.getUniqueId());
        PlayerInventory inv = p.getInventory();
        inv.addItem(espada(Material.WOOD_SWORD, e));
        int a = armadura.getOrDefault(p.getUniqueId(), 0);
        inv.setHelmet(proteger(U.cuero(Material.LEATHER_HELMET, e.cuero), e));
        inv.setChestplate(proteger(U.cuero(Material.LEATHER_CHESTPLATE, e.cuero), e));
        Material[][] piernas = {{Material.LEATHER_LEGGINGS, Material.LEATHER_BOOTS}, {Material.CHAINMAIL_LEGGINGS, Material.CHAINMAIL_BOOTS},
                {Material.IRON_LEGGINGS, Material.IRON_BOOTS}, {Material.DIAMOND_LEGGINGS, Material.DIAMOND_BOOTS}};
        inv.setLeggings(proteger(a == 0 ? U.cuero(Material.LEATHER_LEGGINGS, e.cuero) : new ItemStack(piernas[a][0]), e));
        inv.setBoots(proteger(a == 0 ? U.cuero(Material.LEATHER_BOOTS, e.cuero) : new ItemStack(piernas[a][1]), e));
        if (tijeras.contains(p.getUniqueId())) inv.addItem(new ItemStack(Material.SHEARS));
        Integer pi = pico.get(p.getUniqueId());
        if (pi != null) { pi = Math.max(0, pi - 1); pico.put(p.getUniqueId(), pi); inv.addItem(Tienda.herramienta(true, pi)); }
        Integer ha = hacha.get(p.getUniqueId());
        if (ha != null) { ha = Math.max(0, ha - 1); hacha.put(p.getUniqueId(), ha); inv.addItem(Tienda.herramienta(false, ha)); }
    }

    ItemStack espada(Material m, Equipo e) {
        ItemStack i = new ItemStack(m);
        if (e != null && e.afilado > 0) i.addUnsafeEnchantment(Enchantment.DAMAGE_ALL, 1);
        return i;
    }

    ItemStack proteger(ItemStack i, Equipo e) {
        if (e != null && e.proteccion > 0) i.addUnsafeEnchantment(Enchantment.PROTECTION_ENVIRONMENTAL, e.proteccion);
        return i;
    }

    void ponerArmadura(Player p) {
        Equipo e = equipoDe.get(p.getUniqueId());
        int a = armadura.getOrDefault(p.getUniqueId(), 0);
        Material[][] piernas = {{Material.LEATHER_LEGGINGS, Material.LEATHER_BOOTS}, {Material.CHAINMAIL_LEGGINGS, Material.CHAINMAIL_BOOTS},
                {Material.IRON_LEGGINGS, Material.IRON_BOOTS}, {Material.DIAMOND_LEGGINGS, Material.DIAMOND_BOOTS}};
        if (a > 0) {
            p.getInventory().setLeggings(proteger(new ItemStack(piernas[a][0]), e));
            p.getInventory().setBoots(proteger(new ItemStack(piernas[a][1]), e));
        }
    }

    void aplicarMejoras(Equipo e) {
        for (UUID m : e.miembros) {
            Player p = Bukkit.getPlayer(m);
            if (p == null || fantasmas.contains(m)) continue;
            for (ItemStack i : p.getInventory().getContents())
                if (i != null && i.getType().name().endsWith("_SWORD") && e.afilado > 0) i.addUnsafeEnchantment(Enchantment.DAMAGE_ALL, 1);
            for (ItemStack i : p.getInventory().getArmorContents())
                if (i != null && i.getType() != Material.AIR && e.proteccion > 0) i.addUnsafeEnchantment(Enchantment.PROTECTION_ENVIRONMENTAL, e.proteccion);
        }
    }

    @Override
    boolean reaparece(Player p) {
        Equipo e = equipoDe.get(p.getUniqueId());
        return e != null && e.cama;
    }

    @Override
    void alSegundo() {
        if (--sigDiam <= 0) { sigDiam = esc(new int[]{0, 30, 23, 12}[tierDiam]); for (Location g : diamantes) soltar(g, Material.DIAMOND, 4); }
        if (--sigEsm <= 0) { sigEsm = esc(new int[]{0, 65, 50, 35}[tierEsm]); for (Location g : esmeraldas) soltar(g, Material.EMERALD, 2); }
        int[] subidas = {esc(360), esc(720)};
        if (segundos == subidas[0]) { tierDiam = 2; todos(T.genMejorado(true, 2)); }
        if (segundos == subidas[0] + esc(120)) { tierEsm = 2; todos(T.genMejorado(false, 2)); }
        if (segundos == subidas[1]) { tierDiam = 3; todos(T.genMejorado(true, 3)); }
        if (segundos == subidas[1] + esc(120)) { tierEsm = 3; todos(T.genMejorado(false, 3)); }
        for (int i = 1; i < holosDiamante.size(); i += 2) holosDiamante.get(i).setCustomName(T.apareceEn(sigDiam));
        for (int i = 1; i < holosEsmeralda.size(); i += 2) holosEsmeralda.get(i).setCustomName(T.apareceEn(sigEsm));
        // estanque de curación
        for (Equipo e : equipos) {
            if (!e.curacion) continue;
            for (UUID m : e.miembros) {
                Player p = Bukkit.getPlayer(m);
                if (p != null && !fantasmas.contains(m) && p.getLocation().distanceSquared(e.spawn) < 144)
                    p.addPotionEffect(new PotionEffect(PotionEffectType.REGENERATION, 60, 0), true);
            }
        }
        if (segundos >= esc(1500)) terminar(null);
    }

    @Override
    void alTick(int tick) {
        if (fase != Fase.JUGANDO) return;
        for (Equipo e : equipos) {
            if (e.eliminado || e.gen == null) continue;
            int cadaHierro = new int[]{20, 15, 10, 7, 5}[Math.min(4, e.forja)];
            if (tick % cadaHierro == 0) soltar(e.gen, Material.IRON_INGOT, 48);
            if (tick % 120 == 0) soltar(e.gen, Material.GOLD_INGOT, 12);
        }
    }

    void soltar(Location l, Material m, int max) {
        int hay = 0;
        for (Entity en : l.getWorld().getNearbyEntities(l, 1.5, 1.5, 1.5))
            if (en instanceof Item && ((Item) en).getItemStack().getType() == m) hay += ((Item) en).getItemStack().getAmount();
        if (hay >= max) return;
        Item it = l.getWorld().dropItem(l, new ItemStack(m));
        it.setVelocity(new Vector(0, 0, 0));
    }

    @Override
    List<String> lineas(Player p) {
        if (fase == Fase.ESPERANDO || fase == Fase.CUENTA) return lineasEspera();
        List<String> l = new ArrayList<>();
        l.add("§7" + new java.text.SimpleDateFormat("MM/dd/yy").format(new java.util.Date()) + " §8" + servidor());
        l.add("");
        l.add(tierDiam < 3 ? T.diamante(tierDiam + 1, U.tiempo((tierDiam == 1 ? esc(360) : esc(720)) - segundos)) : T.t("§fGame End in §a", "§fFin en §a") + U.tiempo(esc(1500) - segundos));
        l.add("");
        Equipo mio = equipoDe.get(p.getUniqueId());
        for (Equipo e : equipos) {
            String estado;
            if (e.cama) estado = "§a✔";
            else {
                int vivos = 0;
                for (UUID m : e.miembros) if (jugadores.contains(m) && !eliminados.contains(m)) vivos++;
                estado = vivos > 0 ? "§a" + vivos : "§c✘";
            }
            l.add(e.color + e.letra + " §f" + T.t(e.en, e.es) + ": " + estado + (e == mio ? " §7" + T.tu() : ""));
        }
        l.add("");
        int[] s = stats.get(p.getUniqueId());
        if (s != null) {
            l.add("§f" + T.kills() + ": §a" + s[0]);
            l.add("§f" + T.finales() + ": §a" + s[1]);
            l.add("§f" + T.camas() + ": §a" + s[2]);
            l.add("");
        }
        l.add("§eserver.arena");
        return l;
    }

    // ------------------------------------------------------------- bloques y camas ---
    boolean puedeColocar(Block b) {
        if (b.getY() < MIN_Y || b.getY() > MAX_Y) return false;
        for (Equipo e : equipos) if (e.gen != null && e.gen.getBlock().getLocation().distanceSquared(b.getLocation()) < 2) return false;
        return true;
    }

    void colocado(Block b) { colocados.add(clave(b)); }

    boolean esColocado(Block b) { return colocados.contains(clave(b)); }

    void quitado(Block b) { colocados.remove(clave(b)); }

    /** Devuelve true si el bloque era una cama de algún equipo (y la gestiona). */
    boolean romperCama(Player p, Block b) {
        if (b.getType() != Material.BED_BLOCK) return false;
        for (Equipo e : equipos) {
            if (e.camaBloques == null) continue;
            for (Block cb : e.camaBloques) {
                if (!cb.getLocation().equals(b.getLocation())) continue;
                if (equipoDe.get(p.getUniqueId()) == e) { p.sendMessage(T.tuCama()); return true; }
                for (Block x : e.camaBloques) U.poner(x, Material.AIR, 0);
                e.cama = false;
                int[] s = stats.get(p.getUniqueId());
                if (s != null) s[2]++;
                todos("");
                todos(T.camaRota(e.nombre(), nombre(p)));
                todos("");
                for (UUID m : e.miembros) {
                    Player q = Bukkit.getPlayer(m);
                    if (q != null) q.sendTitle(T.camaRotaTitulo(), T.camaRotaSub());
                }
                comprobarEquipo(e);
                comprobarFin();
                return true;
            }
        }
        return true;
    }
}
