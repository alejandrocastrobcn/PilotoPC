package arena;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Random;

import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.Color;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.block.BlockFace;
import org.bukkit.craftbukkit.v1_8_R3.entity.CraftEntity;
import org.bukkit.entity.ArmorStand;
import org.bukkit.entity.Entity;
import org.bukkit.entity.EntityType;
import org.bukkit.entity.Player;
import org.bukkit.entity.Villager;
import org.bukkit.generator.ChunkGenerator;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.inventory.meta.LeatherArmorMeta;
import org.bukkit.potion.PotionEffect;

/** Utilidades: mundo vacío, objetos con nombre, construir islas, NPC. */
final class U {
    private U() {}

    static final Random AZAR = new Random();

    /** Generador de mundo vacío (todo vacío: las islas se construyen por código). */
    static final class Vacio extends ChunkGenerator {
        @Override
        public byte[][] generateBlockSections(World w, Random r, int x, int z, BiomeGrid b) {
            return new byte[16][];
        }

        @Override
        public Location getFixedSpawnLocation(World w, Random r) {
            return new Location(w, 0, 100, 0);
        }
    }

    static ItemStack item(Material m, int n, int data, String nombre, String... lore) {
        ItemStack i = new ItemStack(m, n, (short) data);
        ItemMeta meta = i.getItemMeta();
        if (meta != null) {
            if (nombre != null) meta.setDisplayName(nombre);
            if (lore.length > 0) meta.setLore(new ArrayList<>(Arrays.asList(lore)));
            i.setItemMeta(meta);
        }
        return i;
    }

    static ItemStack cuero(Material m, Color c) {
        ItemStack i = new ItemStack(m);
        LeatherArmorMeta meta = (LeatherArmorMeta) i.getItemMeta();
        meta.setColor(c);
        i.setItemMeta(meta);
        return i;
    }

    static String limpio(String s) { return s == null ? "" : ChatColor.stripColor(s); }

    static void llenar(World w, int x1, int y1, int z1, int x2, int y2, int z2, Material m, int data) {
        for (int x = Math.min(x1, x2); x <= Math.max(x1, x2); x++)
            for (int y = Math.min(y1, y2); y <= Math.max(y1, y2); y++)
                for (int z = Math.min(z1, z2); z <= Math.max(z1, z2); z++)
                    poner(w.getBlockAt(x, y, z), m, data);
    }

    @SuppressWarnings("deprecation")
    static void poner(Block b, Material m, int data) {
        b.setTypeIdAndData(m.getId(), (byte) data, false);
    }

    /** Cama de 2 bloques: pie en `pie`, cabeza hacia `dir`. */
    @SuppressWarnings("deprecation")
    static Block[] cama(Location pie, BlockFace dir) {
        int d;
        switch (dir) {
            case SOUTH: d = 0; break;
            case WEST: d = 1; break;
            case NORTH: d = 2; break;
            default: d = 3;
        }
        Block a = pie.getBlock(), b = a.getRelative(dir);
        a.setTypeIdAndData(Material.BED_BLOCK.getId(), (byte) d, false);
        b.setTypeIdAndData(Material.BED_BLOCK.getId(), (byte) (d | 8), false);
        return new Block[]{a, b};
    }

    /** Villager quieto (sin IA), con nombre visible o sin nombre (y entonces con hologramas encima). */
    static Villager npc(Location l, String nombre, boolean nombreEnElNpc, String... holos) {
        Villager v = (Villager) l.getWorld().spawnEntity(l, EntityType.VILLAGER);
        sinIA(v);
        if (nombreEnElNpc) {
            v.setCustomName(nombre);
            v.setCustomNameVisible(true);
        }
        double y = 2.35;
        for (String h : holos) {
            holo(l.clone().add(0, y - 2, 0), h);
            y -= 0.27;
        }
        return v;
    }

    static ArmorStand holo(Location l, String texto) {
        ArmorStand a = (ArmorStand) l.getWorld().spawnEntity(l, EntityType.ARMOR_STAND);
        a.setVisible(false);
        a.setGravity(false);
        a.setSmall(true);
        a.setCustomName(texto);
        a.setCustomNameVisible(true);
        a.setMarker(true);
        return a;
    }

    static void sinIA(Entity e) {
        net.minecraft.server.v1_8_R3.Entity nms = ((CraftEntity) e).getHandle();
        net.minecraft.server.v1_8_R3.NBTTagCompound tag = new net.minecraft.server.v1_8_R3.NBTTagCompound();
        nms.e(tag);
        tag.setInt("NoAI", 1);
        tag.setInt("Silent", 1);
        tag.setInt("Invulnerable", 1);
        nms.f(tag);
    }

    static void limpiarJugador(Player p) {
        p.getInventory().clear();
        p.getInventory().setArmorContents(null);
        for (PotionEffect e : p.getActivePotionEffects()) p.removePotionEffect(e.getType());
        p.setHealth(20);
        p.setFoodLevel(20);
        p.setSaturation(20);
        p.setFireTicks(0);
        p.setFallDistance(0);
        p.setExp(0);
        p.setLevel(0);
        p.setAllowFlight(false);
        p.setFlying(false);
        for (Player o : Bukkit.getOnlinePlayers()) {
            o.showPlayer(p);
            p.showPlayer(o);
        }
    }

    static int contar(Player p, Material m) {
        int n = 0;
        for (ItemStack i : p.getInventory().getContents()) if (i != null && i.getType() == m) n += i.getAmount();
        return n;
    }

    static void quitar(Player p, Material m, int n) {
        ItemStack[] c = p.getInventory().getContents();
        for (int k = 0; k < c.length && n > 0; k++) {
            ItemStack i = c[k];
            if (i == null || i.getType() != m) continue;
            int q = Math.min(n, i.getAmount());
            n -= q;
            if (q == i.getAmount()) p.getInventory().setItem(k, null);
            else i.setAmount(i.getAmount() - q);
        }
        p.updateInventory();
    }

    static String tiempo(int s) {
        s = Math.max(0, s);
        return (s / 60) + ":" + String.format("%02d", s % 60);
    }

    static List<Block> alrededor(Location c, int r) {
        List<Block> l = new ArrayList<>();
        for (int x = -r; x <= r; x++)
            for (int y = -r; y <= r; y++)
                for (int z = -r; z <= r; z++) l.add(c.getBlock().getRelative(x, y, z));
        return l;
    }

    static float yawHacia(Location desde, Location hacia) {
        double dx = hacia.getX() - desde.getX(), dz = hacia.getZ() - desde.getZ();
        return (float) Math.toDegrees(Math.atan2(-dx, dz));
    }
}
