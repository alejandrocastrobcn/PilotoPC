package arena;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;

import org.bukkit.Bukkit;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.block.Block;
import org.bukkit.block.Chest;
import org.bukkit.enchantments.Enchantment;
import org.bukkit.entity.Player;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.ItemStack;

/** Skywars de prueba: islas en círculo con jaulas y cofres, isla central con mejores cofres y relleno. */
final class Skywars extends Partida {
    static final int R = 26;
    final boolean insane;
    final List<Location> cofresIsla = new ArrayList<>(), cofresCentro = new ArrayList<>();
    final List<Location> jaulas = new ArrayList<>();
    int relleno;
    long abiertas = 0;

    Skywars(Arena a, int id, String modo, int nEquipos, int tam, boolean insane) {
        super(a, id, modo, nEquipos, tam);
        this.insane = insane;
    }

    @Override boolean esBedwars() { return false; }

    @Override String titulo() { return T.swTitulo(); }

    @Override
    void construir() {
        // centro
        U.llenar(w, ox - 4, Y, -4, ox + 4, Y, 4, Material.STONE, 0);
        U.llenar(w, ox - 3, Y - 1, -3, ox + 3, Y - 2, 3, Material.STONE, 0);
        int[][] cc = {{-2, -2}, {2, 2}, {-2, 2}, {2, -2}};
        for (int[] c : cc) cofre(new Location(w, ox + c[0], Y + 1, c[1]), cofresCentro);
        // islas
        for (Equipo e : equipos) {
            double ang = Math.toRadians(360.0 * e.n / nEquipos);
            int cx = ox + (int) Math.round(Math.sin(ang) * R), cz = (int) Math.round(Math.cos(ang) * R);
            U.llenar(w, cx - 2, Y - 2, cz - 2, cx + 2, Y - 1, cz + 2, Material.DIRT, 0);
            U.llenar(w, cx - 2, Y, cz - 2, cx + 2, Y, cz + 2, Material.GRASS, 0);
            U.llenar(w, cx - 1, Y - 3, cz - 1, cx + 1, Y - 3, cz + 1, Material.STONE, 0);
            cofre(new Location(w, cx - 2, Y + 1, cz - 2), cofresIsla);
            cofre(new Location(w, cx + 2, Y + 1, cz + 2), cofresIsla);
            cofre(new Location(w, cx + 2, Y + 1, cz - 2), cofresIsla);
            // jaula de cristal 3x3 por dentro (caben 2), 4 bloques por encima de la isla
            int base = Y + 4;
            U.llenar(w, cx - 2, base, cz - 2, cx + 2, base + 4, cz + 2, Material.GLASS, 0);
            U.llenar(w, cx - 1, base + 1, cz - 1, cx + 1, base + 3, cz + 1, Material.AIR, 0);
            jaulas.add(new Location(w, cx, base, cz));
            e.spawn = new Location(w, cx + 0.5, base + 1, cz + 0.5);
            e.spawn.setYaw(U.yawHacia(e.spawn, new Location(w, ox, Y, 0)));
        }
        rellenar();
        relleno = esc(180);
    }

    static int esc(int s) { return Math.max(3, (int) Math.round(s * Arena.ESCALA)); }

    void cofre(Location l, List<Location> lista) {
        U.poner(l.getBlock(), Material.CHEST, 0);
        lista.add(l);
    }

    void rellenar() {
        for (int i = 0; i < cofresIsla.size(); i++) llenarCofre(cofresIsla.get(i), false, i % 3);
        for (Location l : cofresCentro) llenarCofre(l, true, 3);
    }

    void llenarCofre(Location l, boolean centro, int tipo) {
        Block b = l.getBlock();
        if (b.getType() != Material.CHEST) return;
        Inventory inv = ((Chest) b.getState()).getBlockInventory();
        inv.clear();
        List<ItemStack> cosas = new ArrayList<>();
        java.util.Random r = U.AZAR;
        if (!centro) {
            // cada isla trae seguro bloques, una espada y algo de armadura (en el cofre 0)
            if (tipo == 0) {
                cosas.add(new ItemStack(r.nextBoolean() ? Material.COBBLESTONE : Material.WOOD, 32));
                cosas.add(new ItemStack(insane ? Material.IRON_SWORD : Material.STONE_SWORD));
                cosas.add(new ItemStack(insane ? Material.IRON_CHESTPLATE : Material.CHAINMAIL_CHESTPLATE));
                cosas.add(new ItemStack(Material.COOKED_BEEF, 4));
            } else if (tipo == 1) {
                cosas.add(new ItemStack(Material.WOOD, 24));
                cosas.add(new ItemStack(pick(r, Material.IRON_HELMET, Material.IRON_LEGGINGS, Material.CHAINMAIL_BOOTS, Material.IRON_BOOTS)));
                cosas.add(new ItemStack(pick(r, Material.SNOW_BALL, Material.EGG), 8 + r.nextInt(9)));
                cosas.add(new ItemStack(Material.STONE_PICKAXE));
            } else {
                cosas.add(new ItemStack(Material.COBBLESTONE, 16 + r.nextInt(17)));
                if (r.nextBoolean()) { cosas.add(new ItemStack(Material.BOW)); cosas.add(new ItemStack(Material.ARROW, 8 + r.nextInt(9))); }
                cosas.add(new ItemStack(Material.GOLDEN_APPLE, 1 + (insane ? 1 : 0)));
                if (r.nextInt(3) == 0) cosas.add(new ItemStack(Material.WATER_BUCKET));
                if (insane || r.nextInt(4) == 0) cosas.add(new ItemStack(Material.ENDER_PEARL));
            }
        } else {
            cosas.add(new ItemStack(pick(r, Material.DIAMOND_HELMET, Material.DIAMOND_CHESTPLATE, Material.DIAMOND_LEGGINGS, Material.DIAMOND_BOOTS)));
            ItemStack espada = new ItemStack(insane ? Material.DIAMOND_SWORD : pick(r, Material.IRON_SWORD, Material.DIAMOND_SWORD));
            if (insane || r.nextBoolean()) espada.addUnsafeEnchantment(Enchantment.DAMAGE_ALL, 1 + (insane ? 1 : 0));
            cosas.add(espada);
            cosas.add(new ItemStack(Material.ENDER_PEARL, 1 + r.nextInt(2)));
            cosas.add(new ItemStack(Material.GOLDEN_APPLE, 2));
            ItemStack arco = new ItemStack(Material.BOW);
            arco.addUnsafeEnchantment(Enchantment.ARROW_DAMAGE, 1 + r.nextInt(2));
            cosas.add(arco);
            cosas.add(new ItemStack(Material.ARROW, 16));
            cosas.add(new ItemStack(Material.WOOD, 32));
        }
        List<Integer> huecos = new ArrayList<>();
        for (int i = 0; i < inv.getSize(); i++) huecos.add(i);
        Collections.shuffle(huecos, r);
        for (int i = 0; i < cosas.size() && i < huecos.size(); i++) inv.setItem(huecos.get(i), cosas.get(i));
    }

    static Material pick(java.util.Random r, Material... ms) { return ms[r.nextInt(ms.length)]; }

    @Override
    Location esperaDe(Player p) {
        Equipo e = equipoDe.get(p.getUniqueId());
        return e != null ? e.spawn : new Location(w, ox + 0.5, Y + 20, 0.5);
    }

    @Override
    void segundo() {
        if (fase == Fase.CUENTA) {   // en Skywars la cuenta atrás se vive dentro de la jaula
            if (cuenta <= 5 || cuenta % 10 == 0) {
                todos(T.jaulasEn(cuenta));
                if (cuenta <= 5) tituloTodos("§c" + cuenta, T.t("§eCages open soon", "§eLas jaulas se abren pronto"));
            }
            if (--cuenta <= 0) empezar();
            for (Player p : online()) marcador(p);
            return;
        }
        super.segundo();
    }

    @Override
    void alEmpezar() {
        for (Location j : jaulas) {
            int x = j.getBlockX(), y = j.getBlockY(), z = j.getBlockZ();
            U.llenar(w, x - 2, y, z - 2, x + 2, y + 4, z + 2, Material.AIR, 0);
        }
        abiertas = System.currentTimeMillis();
        for (Player p : online()) {
            p.setGameMode(GameMode.SURVIVAL);
            p.getInventory().clear();
            for (String l : T.swInicio().split("\n")) p.sendMessage(l);
            p.sendTitle(T.t("§a§lFIGHT!", "§a§l¡A LUCHAR!"), "");
        }
    }

    @Override
    void kit(Player p) {}

    @Override
    boolean reaparece(Player p) { return false; }

    @Override
    void alSegundo() {
        if (--relleno == 0) {
            rellenar();
            todos(T.rellenado());
            relleno = esc(180);
        }
        if (segundos >= esc(900)) terminar(null);
    }

    @Override
    void alTick(int tick) {}

    @Override
    List<String> lineas(Player p) {
        if (fase == Fase.ESPERANDO || fase == Fase.CUENTA) return lineasEspera();
        List<String> l = new ArrayList<>();
        l.add("§7" + servidor());
        l.add("");
        l.add(T.siguiente());
        l.add(T.relleno(U.tiempo(relleno)));
        l.add("");
        int vivos = 0;
        for (UUID u : jugadores) if (!eliminados.contains(u)) vivos++;
        l.add(T.quedan(vivos));
        l.add("");
        int[] s = stats.get(p.getUniqueId());
        l.add("§f" + T.kills() + ": §a" + (s == null ? 0 : s[0]));
        l.add("");
        l.add(T.mapa());
        l.add(T.modo(insane));
        l.add("");
        l.add("§eserver.arena");
        return l;
    }

    boolean caidaProtegida() { return System.currentTimeMillis() - abiertas < 5000; }
}
