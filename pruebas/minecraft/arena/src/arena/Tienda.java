package arena;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.enchantments.Enchantment;
import org.bukkit.entity.Player;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;

/** Tienda y mejoras de Bedwars en menús de cofre, con el coste en la descripción (como los servidores grandes). */
final class Tienda {
    private Tienda() {}

    static final class Art {
        final String id, en, es, moneda, cat;
        final Material m;
        final int n, data, coste;

        Art(String id, String cat, Material m, int n, int data, int coste, String moneda, String en, String es) {
            this.id = id; this.cat = cat; this.m = m; this.n = n; this.data = data; this.coste = coste; this.moneda = moneda; this.en = en; this.es = es;
        }

        String nombre() { return T.t(en, es); }
    }

    static final Map<String, Art> ART = new LinkedHashMap<>();
    static final String[][] CATS = {{"quick", "Quick Buy", "Compra rápida"}, {"blocks", "Blocks", "Bloques"}, {"melee", "Melee", "Cuerpo a cuerpo"},
            {"armor", "Armor", "Armadura"}, {"tools", "Tools", "Herramientas"}, {"ranged", "Ranged", "A distancia"},
            {"potions", "Potions", "Pociones"}, {"utility", "Utility", "Utilidad"}};
    static final Material[] ICONO_CAT = {Material.NETHER_STAR, Material.HARD_CLAY, Material.GOLD_SWORD, Material.CHAINMAIL_BOOTS,
            Material.STONE_PICKAXE, Material.BOW, Material.BREWING_STAND_ITEM, Material.TNT};
    static final String[] RAPIDA = {"wool", "stone_sword", "chain", "pickaxe", "bow", "gapple", "tnt",
            "planks", "iron_sword", "iron_armor", "shears", "arrow", "fireball", "pearl",
            "endstone", "diamond_sword", "diamond_armor", "axe", "water", "speed", "obsidian"};

    static void art(String id, String cat, Material m, int n, int data, int coste, String moneda, String en, String es) {
        ART.put(id, new Art(id, cat, m, n, data, coste, moneda, en, es));
    }

    static {
        art("wool", "blocks", Material.WOOL, 16, 0, 4, "iron", "Wool", "Lana");
        art("clay", "blocks", Material.STAINED_CLAY, 16, 0, 12, "iron", "Hardened Clay", "Arcilla");
        art("glass", "blocks", Material.STAINED_GLASS, 4, 0, 12, "iron", "Blast-Proof Glass", "Cristal antiexplosiones");
        art("endstone", "blocks", Material.ENDER_STONE, 12, 0, 24, "iron", "End Stone", "Piedra del End");
        art("ladder", "blocks", Material.LADDER, 8, 0, 4, "iron", "Ladder", "Escalera de mano");
        art("planks", "blocks", Material.WOOD, 16, 0, 4, "gold", "Wood", "Madera");
        art("obsidian", "blocks", Material.OBSIDIAN, 4, 0, 4, "emerald", "Obsidian", "Obsidiana");
        art("stone_sword", "melee", Material.STONE_SWORD, 1, 0, 10, "iron", "Stone Sword", "Espada de piedra");
        art("iron_sword", "melee", Material.IRON_SWORD, 1, 0, 7, "gold", "Iron Sword", "Espada de hierro");
        art("diamond_sword", "melee", Material.DIAMOND_SWORD, 1, 0, 4, "emerald", "Diamond Sword", "Espada de diamante");
        art("kb_stick", "melee", Material.STICK, 1, 0, 5, "gold", "Stick (Knockback I)", "Palo (Empuje I)");
        art("chain", "armor", Material.CHAINMAIL_BOOTS, 1, 0, 24, "iron", "Permanent Chainmail Armor", "Armadura de malla permanente");
        art("iron_armor", "armor", Material.IRON_BOOTS, 1, 0, 12, "gold", "Permanent Iron Armor", "Armadura de hierro permanente");
        art("diamond_armor", "armor", Material.DIAMOND_BOOTS, 1, 0, 6, "emerald", "Permanent Diamond Armor", "Armadura de diamante permanente");
        art("shears", "tools", Material.SHEARS, 1, 0, 20, "iron", "Permanent Shears", "Tijeras permanentes");
        art("pickaxe", "tools", Material.WOOD_PICKAXE, 1, 0, 10, "iron", "Wooden Pickaxe", "Pico de madera");
        art("axe", "tools", Material.WOOD_AXE, 1, 0, 10, "iron", "Wooden Axe", "Hacha de madera");
        art("arrow", "ranged", Material.ARROW, 8, 0, 2, "gold", "Arrow", "Flechas");
        art("bow", "ranged", Material.BOW, 1, 0, 12, "gold", "Bow", "Arco");
        art("bow_power", "ranged", Material.BOW, 1, 0, 20, "gold", "Bow (Power I)", "Arco (Poder I)");
        art("speed", "potions", Material.POTION, 1, 8226, 1, "emerald", "Speed II Potion (45 seconds)", "Poción de velocidad II (45 s)");
        art("jump", "potions", Material.POTION, 1, 8203, 1, "emerald", "Jump V Potion (45 seconds)", "Poción de salto V (45 s)");
        art("invis", "potions", Material.POTION, 1, 8206, 2, "emerald", "Invisibility Potion (30 seconds)", "Poción de invisibilidad (30 s)");
        art("gapple", "utility", Material.GOLDEN_APPLE, 1, 0, 3, "gold", "Golden Apple", "Manzana de oro");
        art("fireball", "utility", Material.FIREBALL, 1, 0, 40, "iron", "Fireball", "Bola de fuego");
        art("tnt", "utility", Material.TNT, 1, 0, 4, "gold", "TNT", "TNT");
        art("pearl", "utility", Material.ENDER_PEARL, 1, 0, 4, "emerald", "Ender Pearl", "Perla de ender");
        art("water", "utility", Material.WATER_BUCKET, 1, 0, 3, "gold", "Water Bucket", "Cubo de agua");
    }

    static Material moneda(String m) {
        switch (m) {
            case "iron": return Material.IRON_INGOT;
            case "gold": return Material.GOLD_INGOT;
            case "diamond": return Material.DIAMOND;
            default: return Material.EMERALD;
        }
    }

    static String tituloCat(String cat) {
        for (String[] c : CATS) if (c[0].equals(cat)) return T.t(c[1], c[2]);
        return T.compraRapida();
    }

    static String catDeTitulo(String titulo) {
        for (String[] c : CATS) if (c[1].equals(titulo) || c[2].equals(titulo)) return c[0];
        return null;
    }

    static ItemStack herramienta(boolean pico, int tier) {
        Material[] p = {Material.WOOD_PICKAXE, Material.IRON_PICKAXE, Material.GOLD_PICKAXE, Material.DIAMOND_PICKAXE};
        Material[] a = {Material.WOOD_AXE, Material.STONE_AXE, Material.IRON_AXE, Material.DIAMOND_AXE};
        ItemStack i = new ItemStack((pico ? p : a)[Math.max(0, Math.min(3, tier))]);
        i.addUnsafeEnchantment(Enchantment.DIG_SPEED, tier >= 2 ? 2 : 1);
        return i;
    }

    static void abrir(Player p, Bedwars bw, String cat) {
        Inventory inv = Bukkit.createInventory(null, 54, tituloCat(cat));
        for (int i = 0; i < CATS.length; i++)
            inv.setItem(i, U.item(ICONO_CAT[i], 1, 0, "§a" + T.t(CATS[i][1], CATS[i][2]), T.t("§eClick to view!", "§e¡Clic para ver!")));
        for (int i = 9; i < 18; i++) inv.setItem(i, U.item(Material.STAINED_GLASS_PANE, 1, cat.equals(CATS[0][0]) && i == 9 ? 5 : 7, " "));
        List<Art> lista = new ArrayList<>();
        if (cat.equals("quick")) for (String id : RAPIDA) lista.add(ART.get(id));
        else for (Art a : ART.values()) if (a.cat.equals(cat)) lista.add(a);
        int[] huecos = {19, 20, 21, 22, 23, 24, 25, 28, 29, 30, 31, 32, 33, 34, 37, 38, 39, 40, 41, 42, 43};
        for (int i = 0; i < lista.size() && i < huecos.length; i++) inv.setItem(huecos[i], icono(p, bw, lista.get(i)));
        p.openInventory(inv);
    }

    static ItemStack icono(Player p, Bedwars bw, Art a) {
        Partida.Equipo e = bw.equipoDe.get(p.getUniqueId());
        int data = (a.m == Material.WOOL || a.m == Material.STAINED_CLAY || a.m == Material.STAINED_GLASS) && e != null ? e.lana : a.data;
        Material m = a.m;
        String nombre = a.nombre();
        int coste = a.coste;
        String moneda = a.moneda;
        if (a.id.equals("pickaxe") || a.id.equals("axe")) {   // muestra el siguiente nivel
            boolean pico = a.id.equals("pickaxe");
            Integer t = (pico ? bw.pico : bw.hacha).get(p.getUniqueId());
            int sig = t == null ? 0 : Math.min(3, t + 1);
            m = herramienta(pico, sig).getType();
            int[] costes = {10, 10, 3, 6};
            String[] monedas = {"iron", "iron", "gold", "gold"};
            coste = costes[sig];
            moneda = monedas[sig];
            String[][] n = pico ? new String[][]{{"Wooden Pickaxe", "Pico de madera"}, {"Iron Pickaxe", "Pico de hierro"}, {"Golden Pickaxe", "Pico de oro"}, {"Diamond Pickaxe", "Pico de diamante"}}
                    : new String[][]{{"Wooden Axe", "Hacha de madera"}, {"Stone Axe", "Hacha de piedra"}, {"Iron Axe", "Hacha de hierro"}, {"Diamond Axe", "Hacha de diamante"}};
            nombre = T.t(n[sig][0], n[sig][1]);
        }
        boolean llega = U.contar(p, moneda(moneda)) >= coste;
        return U.item(m, a.n, data, (llega ? "§a" : "§c") + nombre, T.coste(coste, moneda), "", llega ? T.clicComprar()
                : T.t("§cYou don't have enough " + T.nombreMoneda(moneda, 2) + "!", "§c¡No tienes suficiente " + T.nombreMoneda(moneda, 1) + "!"));
    }

    /** Clic en el menú de la tienda. */
    static void clic(Player p, Bedwars bw, String titulo, int slot, ItemStack actual) {
        if (slot >= 0 && slot < CATS.length) { abrir(p, bw, CATS[slot][0]); return; }
        if (actual == null || actual.getType() == Material.AIR || !actual.hasItemMeta() || actual.getItemMeta().getDisplayName() == null) return;
        String nombre = U.limpio(actual.getItemMeta().getDisplayName());
        Art a = null;
        for (Art x : ART.values()) if (x.en.equals(nombre) || x.es.equals(nombre)) a = x;
        boolean esPico = nombre.contains("Pickaxe") || nombre.startsWith("Pico"), esHacha = nombre.endsWith(" Axe") || nombre.startsWith("Hacha");
        if (esPico) a = ART.get("pickaxe");
        if (esHacha) a = ART.get("axe");
        if (a == null) return;
        comprar(p, bw, a);
        String cat = catDeTitulo(titulo);
        abrir(p, bw, cat == null ? "quick" : cat);
    }

    static void comprar(Player p, Bedwars bw, Art a) {
        Partida.Equipo e = bw.equipoDe.get(p.getUniqueId());
        int coste = a.coste;
        String moneda = a.moneda;
        boolean pico = a.id.equals("pickaxe"), hacha = a.id.equals("axe");
        int sig = 0;
        if (pico || hacha) {
            Integer t = (pico ? bw.pico : bw.hacha).get(p.getUniqueId());
            if (t != null && t >= 3) { p.sendMessage(T.yaTienes()); return; }
            sig = t == null ? 0 : t + 1;
            coste = new int[]{10, 10, 3, 6}[sig];
            moneda = new String[]{"iron", "iron", "gold", "gold"}[sig];
        }
        if (a.cat.equals("armor")) {
            int nivel = a.id.equals("chain") ? 1 : a.id.equals("iron_armor") ? 2 : 3;
            if (bw.armadura.getOrDefault(p.getUniqueId(), 0) >= nivel) { p.sendMessage(T.yaTienes()); return; }
        }
        if (a.id.equals("shears") && bw.tijeras.contains(p.getUniqueId())) { p.sendMessage(T.yaTienes()); return; }
        Material mon = moneda(moneda);
        int tengo = U.contar(p, mon);
        if (tengo < coste) { p.sendMessage(T.noTienes(moneda, coste - tengo)); return; }
        U.quitar(p, mon, coste);
        if (pico || hacha) {
            (pico ? bw.pico : bw.hacha).put(p.getUniqueId(), sig);
            for (int k = 0; k < p.getInventory().getSize(); k++) {
                ItemStack i = p.getInventory().getItem(k);
                if (i != null && i.getType().name().endsWith(pico ? "_PICKAXE" : "_AXE")) p.getInventory().setItem(k, null);
            }
            p.getInventory().addItem(herramienta(pico, sig));
        } else if (a.cat.equals("armor")) {
            bw.armadura.put(p.getUniqueId(), a.id.equals("chain") ? 1 : a.id.equals("iron_armor") ? 2 : 3);
            bw.ponerArmadura(p);
        } else if (a.id.equals("shears")) {
            bw.tijeras.add(p.getUniqueId());
            p.getInventory().addItem(new ItemStack(Material.SHEARS));
        } else if (a.cat.equals("melee") && a.m.name().endsWith("_SWORD")) {
            for (int k = 0; k < p.getInventory().getSize(); k++) {
                ItemStack i = p.getInventory().getItem(k);
                if (i != null && i.getType() == Material.WOOD_SWORD) p.getInventory().setItem(k, null);
            }
            p.getInventory().addItem(bw.espada(a.m, e));
        } else {
            int data = (a.m == Material.WOOL || a.m == Material.STAINED_CLAY || a.m == Material.STAINED_GLASS) && e != null ? e.lana : a.data;
            ItemStack i = new ItemStack(a.m, a.n, (short) data);
            if (a.id.equals("kb_stick")) i.addUnsafeEnchantment(Enchantment.KNOCKBACK, 1);
            if (a.id.equals("bow_power")) i.addUnsafeEnchantment(Enchantment.ARROW_DAMAGE, 1);
            if (a.id.equals("fireball") || a.id.equals("tnt")) {
                ItemMeta meta = i.getItemMeta();
                meta.setDisplayName("§f" + a.nombre());
                i.setItemMeta(meta);
            }
            p.getInventory().addItem(i);
        }
        p.sendMessage(T.comprado(a.nombre()));
        p.updateInventory();
    }

    // ------------------------------------------------------------------ mejoras ---
    static void abrirMejoras(Player p, Bedwars bw) {
        Partida.Equipo e = bw.equipoDe.get(p.getUniqueId());
        if (e == null) return;
        boolean grande = bw.tamEquipo >= 3;
        Inventory inv = Bukkit.createInventory(null, 36, T.mejorasTitulo());
        inv.setItem(10, mejora(T.t("Sharpened Swords", "Espadas afiladas"), Material.IRON_SWORD, e.afilado >= 1, grande ? 8 : 4,
                T.t("§7Your team permanently gains Sharpness I", "§7Tu equipo consigue Filo I para siempre")));
        int[] prot = grande ? new int[]{5, 10, 20, 30} : new int[]{2, 4, 8, 16};
        inv.setItem(11, mejora(T.t("Reinforced Armor ", "Armadura reforzada ") + T.romano(Math.min(4, e.proteccion + 1)), Material.IRON_CHESTPLATE,
                e.proteccion >= 4, e.proteccion >= 4 ? 0 : prot[e.proteccion], T.t("§7Protection on all armor", "§7Protección en toda la armadura")));
        int[] forja = grande ? new int[]{4, 8, 12, 16} : new int[]{2, 4, 6, 8};
        inv.setItem(12, mejora(T.t("Iron Forge ", "Forja de hierro ") + T.romano(Math.min(4, e.forja + 1)), Material.FURNACE,
                e.forja >= 4, e.forja >= 4 ? 0 : forja[e.forja], T.t("§7Faster resource generator", "§7Generador más rápido")));
        inv.setItem(13, mejora(T.t("Heal Pool", "Estanque de curación"), Material.BEACON, e.curacion, grande ? 3 : 1,
                T.t("§7Regeneration near your base", "§7Regeneración cerca de tu base")));
        p.openInventory(inv);
    }

    static ItemStack mejora(String nombre, Material m, boolean comprada, int coste, String desc) {
        return U.item(m, 1, 0, (comprada ? "§a" : "§e") + nombre, desc, "", comprada ? T.t("§aUNLOCKED", "§aDESBLOQUEADA") : T.coste(coste, "diamond"));
    }

    static void clicMejoras(Player p, Bedwars bw, int slot) {
        Partida.Equipo e = bw.equipoDe.get(p.getUniqueId());
        if (e == null) return;
        boolean grande = bw.tamEquipo >= 3;
        int coste;
        String que;
        switch (slot) {
            case 10:
                if (e.afilado >= 1) { p.sendMessage(T.yaTienes()); return; }
                coste = grande ? 8 : 4; que = T.t("Sharpened Swords", "Espadas afiladas"); break;
            case 11:
                if (e.proteccion >= 4) { p.sendMessage(T.yaTienes()); return; }
                coste = (grande ? new int[]{5, 10, 20, 30} : new int[]{2, 4, 8, 16})[e.proteccion];
                que = T.t("Reinforced Armor ", "Armadura reforzada ") + T.romano(e.proteccion + 1); break;
            case 12:
                if (e.forja >= 4) { p.sendMessage(T.yaTienes()); return; }
                coste = (grande ? new int[]{4, 8, 12, 16} : new int[]{2, 4, 6, 8})[e.forja];
                que = T.t("Iron Forge ", "Forja de hierro ") + T.romano(e.forja + 1); break;
            case 13:
                if (e.curacion) { p.sendMessage(T.yaTienes()); return; }
                coste = grande ? 3 : 1; que = T.t("Heal Pool", "Estanque de curación"); break;
            default:
                return;
        }
        int tengo = U.contar(p, Material.DIAMOND);
        if (tengo < coste) { p.sendMessage(T.noTienes("diamond", coste - tengo)); return; }
        U.quitar(p, Material.DIAMOND, coste);
        if (slot == 10) e.afilado = 1;
        if (slot == 11) e.proteccion++;
        if (slot == 12) e.forja++;
        if (slot == 13) e.curacion = true;
        for (java.util.UUID m : e.miembros) {
            Player q = Bukkit.getPlayer(m);
            if (q != null) q.sendMessage(T.mejoraComprada(p.getName(), que));
        }
        bw.aplicarMejoras(e);
        abrirMejoras(p, bw);
    }
}
