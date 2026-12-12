package arena;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import org.bukkit.Bukkit;
import org.bukkit.Difficulty;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.WorldCreator;
import org.bukkit.block.Block;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Fireball;
import org.bukkit.entity.Player;
import org.bukkit.entity.Projectile;
import org.bukkit.entity.TNTPrimed;
import org.bukkit.entity.Villager;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.block.BlockBreakEvent;
import org.bukkit.event.block.BlockPlaceEvent;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.entity.EntityExplodeEvent;
import org.bukkit.event.entity.FoodLevelChangeEvent;
import org.bukkit.event.entity.CreatureSpawnEvent;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.player.AsyncPlayerChatEvent;
import org.bukkit.event.player.PlayerCommandPreprocessEvent;
import org.bukkit.event.player.PlayerDropItemEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerMoveEvent;
import org.bukkit.event.player.PlayerPickupItemEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.weather.WeatherChangeEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.plugin.java.JavaPlugin;

/**
 * Campo de pruebas del bot de PilotoPC: lobby con selector y NPC, /play, party, registro (estilo no premium),
 * Bedwars y Skywars. Opciones (-D al arrancar java): arena.idioma=en|es, arena.auth=true, arena.min=2,
 * arena.cuenta=10, arena.escala=1 (tiempos de los generadores y eventos), arena.fin=8.
 */
public class Arena extends JavaPlugin implements Listener {
    static boolean ES, AUTH;
    static int MIN, CUENTA, FIN_SEGUNDOS;
    static double ESCALA;

    World lobby, juegos;
    final List<Partida> partidas = new ArrayList<>();
    final Map<UUID, Partida> partidaDe = new HashMap<>();
    int siguienteId = 1, tick = 0;
    // party: miembro -> líder; líder -> miembros (incluido él)
    final Map<UUID, UUID> lider = new HashMap<>();
    final Map<UUID, Set<UUID>> grupos = new HashMap<>();
    final Map<UUID, UUID> invitaciones = new HashMap<>();
    // registro estilo no premium
    final Map<String, String> claves = new HashMap<>();
    final Set<UUID> sinLogin = new HashSet<>();

    static final String[][] MODOS = {
            {"bedwars_eight_one", "bw", "8", "1"}, {"bedwars_eight_two", "bw", "8", "2"}, {"bedwars_four_three", "bw", "4", "3"},
            {"bedwars_four_four", "bw", "4", "4"}, {"solo_normal", "sw", "8", "1"}, {"solo_insane", "sw", "8", "1"},
            {"teams_normal", "sw", "4", "2"}, {"teams_insane", "sw", "4", "2"}};
    // nombres de los modos en los menús (en / es)
    static final String[][] NOMBRES = {
            {"bedwars_eight_one", "Solo", "Solo"}, {"bedwars_eight_two", "Doubles", "Dúos"}, {"bedwars_four_three", "3v3v3v3", "Tríos"},
            {"bedwars_four_four", "4v4v4v4", "Cuartetos"}, {"solo_normal", "Solo Normal", "Solo Normal"}, {"solo_insane", "Solo Insane", "Solo Insano"},
            {"teams_normal", "Teams Normal", "Equipos Normal"}, {"teams_insane", "Teams Insane", "Equipos Insano"}};

    @Override
    public void onEnable() {
        ES = "es".equals(System.getProperty("arena.idioma", "en"));
        AUTH = Boolean.getBoolean("arena.auth");
        MIN = Integer.getInteger("arena.min", 2);
        CUENTA = Integer.getInteger("arena.cuenta", 10);
        FIN_SEGUNDOS = Integer.getInteger("arena.fin", 8);
        ESCALA = Double.parseDouble(System.getProperty("arena.escala", "1"));
        lobby = Bukkit.getWorlds().get(0);
        juegos = new WorldCreator("juegos").generator(new U.Vacio()).createWorld();
        for (World w : Arrays.asList(lobby, juegos)) {
            w.setGameRuleValue("doDaylightCycle", "false");
            w.setGameRuleValue("doMobSpawning", "false");
            w.setGameRuleValue("doFireTick", "false");
            w.setGameRuleValue("mobGriefing", "false");
            w.setTime(6000);
            w.setStorm(false);
            w.setDifficulty(Difficulty.EASY);
            for (Entity e : w.getEntities()) if (!(e instanceof Player)) e.remove();
        }
        construirLobby();
        getServer().getPluginManager().registerEvents(this, this);
        Bukkit.getScheduler().runTaskTimer(this, () -> {
            tick++;
            for (Partida p : new ArrayList<>(partidas)) p.alTick(tick);
            if (tick % 20 == 0) {
                for (Partida p : new ArrayList<>(partidas)) p.segundo();
                if (tick % 100 == 0) for (UUID u : sinLogin) {
                    Player p = Bukkit.getPlayer(u);
                    if (p != null) p.sendMessage(claves.containsKey(p.getName().toLowerCase()) ? T.inicia() : T.registrate());
                }
            }
        }, 1L, 1L);
        getLogger().info("ArenaPrueba lista (" + (ES ? "español" : "inglés") + (AUTH ? ", con registro" : "") + ")");
    }

    Location spawnLobby() { return new Location(lobby, 0.5, lobby.getHighestBlockYAt(0, 0) + 0.0, 0.5); }

    void construirLobby() {
        Location s = spawnLobby();
        Location bw = s.clone().add(4, 0, 2), sw = s.clone().add(-4, 0, 2);
        bw.setYaw(U.yawHacia(bw, s));
        sw.setYaw(U.yawHacia(sw, s));
        if (ES) {
            U.npc(bw, "§b§lBEDWARS", true);
            U.npc(sw, "§e§lSKYWARS", true);
        } else {
            U.npc(bw, null, false, "§b§lBED WARS", "§e§lCLICK TO PLAY");
            U.npc(sw, null, false, "§e§lSKYWARS", "§e§lCLICK TO PLAY");
        }
    }

    // ------------------------------------------------------------------- lobby ---
    void alLobby(Player p) {
        Partida pa = partidaDe.remove(p.getUniqueId());
        if (pa != null) pa.salir(p);
        U.limpiarJugador(p);
        p.setGameMode(GameMode.ADVENTURE);
        p.setScoreboard(Bukkit.getScoreboardManager().getMainScoreboard());
        p.teleport(spawnLobby());
        p.getInventory().setItem(0, U.item(Material.COMPASS, 1, 0, T.brujula()));
        p.getInventory().setHeldItemSlot(0);
    }

    UUID liderDe(UUID u) { return lider.get(u); }

    Set<UUID> grupo(UUID l) { return grupos.getOrDefault(l, Collections.singleton(l)); }

    void quitar(Partida p) {
        partidas.remove(p);
        for (UUID u : new ArrayList<>(p.jugadores)) if (partidaDe.get(u) == p) partidaDe.remove(u);
    }

    String[] modo(String id) {
        for (String[] m : MODOS) if (m[0].equalsIgnoreCase(id)) return m;
        return null;
    }

    void jugar(Player p, String id) {
        String[] m = modo(id);
        if (m == null) { p.sendMessage(T.modoDesconocido()); return; }
        UUID l = lider.get(p.getUniqueId());
        if (l != null && !l.equals(p.getUniqueId())) {
            p.sendMessage(T.t("§cOnly the party leader can join games!", "§c¡Solo el líder de la party puede entrar a partidas!"));
            return;
        }
        List<Player> van = new ArrayList<>();
        for (UUID u : grupo(p.getUniqueId())) {
            Player q = Bukkit.getPlayer(u);
            if (q != null) van.add(q);
        }
        Partida destino = null;
        for (Partida pa : partidas) if (pa.modo.equals(m[0]) && pa.cabe(van.size())) { destino = pa; break; }
        if (destino == null) {
            int n = Integer.parseInt(m[2]), t = Integer.parseInt(m[3]);
            destino = m[1].equals("bw") ? new Bedwars(this, siguienteId++, m[0], n, t) : new Skywars(this, siguienteId++, m[0], n, t, m[0].contains("insane"));
            destino.construir();
            partidas.add(destino);
        }
        for (Player q : van) {
            Partida antes = partidaDe.remove(q.getUniqueId());
            if (antes != null) antes.salir(q);
            partidaDe.put(q.getUniqueId(), destino);
            destino.unir(q);
        }
    }

    void abrirMenu(Player p) {
        org.bukkit.inventory.Inventory inv = Bukkit.createInventory(null, 27, T.menu());
        inv.setItem(11, U.item(Material.BED, 1, 0, "§aBed Wars", T.t("§7Click to play!", "§7¡Clic para jugar!")));
        inv.setItem(15, U.item(Material.EYE_OF_ENDER, 1, 0, "§aSkyWars", T.t("§7Click to play!", "§7¡Clic para jugar!")));
        p.openInventory(inv);
    }

    void abrirModos(Player p, boolean bw) {
        org.bukkit.inventory.Inventory inv = Bukkit.createInventory(null, 27, bw ? (ES ? "BedWars" : "Bed Wars") : "SkyWars");
        int[] huecos = {10, 12, 14, 16};
        int k = 0;
        for (String[] n : NOMBRES) {
            boolean esBw = n[0].startsWith("bedwars");
            if (esBw != bw) continue;
            inv.setItem(huecos[k++], U.item(bw ? Material.BED : Material.EYE_OF_ENDER, 1, 0, "§a" + (ES ? n[2] : n[1]),
                    T.t("§7Click to play!", "§7¡Clic para jugar!"), "§8" + n[0]));
        }
        p.openInventory(inv);
    }

    // ------------------------------------------------------------------ eventos ---
    @EventHandler
    public void alEntrar(PlayerJoinEvent ev) {
        Player p = ev.getPlayer();
        ev.setJoinMessage(null);
        alLobby(p);
        if (AUTH) {
            sinLogin.add(p.getUniqueId());
            p.sendMessage(claves.containsKey(p.getName().toLowerCase()) ? T.inicia() : T.registrate());
        }
    }

    @EventHandler
    public void alSalir(PlayerQuitEvent ev) {
        ev.setQuitMessage(null);
        Player p = ev.getPlayer();
        Partida pa = partidaDe.remove(p.getUniqueId());
        if (pa != null) pa.salir(p);
        sinLogin.remove(p.getUniqueId());
        salirParty(p.getUniqueId());
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void comandos(PlayerCommandPreprocessEvent ev) {
        if (!AUTH || !sinLogin.contains(ev.getPlayer().getUniqueId())) return;
        String c = ev.getMessage().toLowerCase();
        if (!(c.startsWith("/register ") || c.startsWith("/reg ") || c.startsWith("/login ") || c.startsWith("/l "))) {
            ev.setCancelled(true);
            ev.getPlayer().sendMessage(claves.containsKey(ev.getPlayer().getName().toLowerCase()) ? T.inicia() : T.registrate());
        }
    }

    @EventHandler
    public void mover(PlayerMoveEvent ev) {
        Player p = ev.getPlayer();
        if (AUTH && sinLogin.contains(p.getUniqueId())) {
            if (ev.getFrom().getBlockX() != ev.getTo().getBlockX() || ev.getFrom().getBlockZ() != ev.getTo().getBlockZ()) ev.setTo(ev.getFrom());
            return;
        }
        Partida pa = partidaDe.get(p.getUniqueId());
        if (ev.getTo().getY() < (pa instanceof Bedwars ? 30 : 20)) {
            if (pa != null && pa.fase == Partida.Fase.JUGANDO && !pa.fantasmas.contains(p.getUniqueId())) pa.morir(p, true);
            else if (pa != null) p.teleport(pa.fantasmas.contains(p.getUniqueId()) ? new Location(pa.w, pa.ox + 0.5, pa.Y + 25, 0.5) : pa.esperaDe(p));
            else p.teleport(spawnLobby());
        }
    }

    @EventHandler(priority = EventPriority.HIGH, ignoreCancelled = true)
    public void dano(EntityDamageEvent ev) {
        if (ev.getEntity() instanceof Villager) { ev.setCancelled(true); return; }
        if (!(ev.getEntity() instanceof Player)) return;
        Player p = (Player) ev.getEntity();
        Partida pa = partidaDe.get(p.getUniqueId());
        if (pa == null || pa.fase != Partida.Fase.JUGANDO || pa.fantasmas.contains(p.getUniqueId())) { ev.setCancelled(true); return; }
        if (ev.getCause() == EntityDamageEvent.DamageCause.FALL && pa instanceof Skywars && ((Skywars) pa).caidaProtegida()) { ev.setCancelled(true); return; }
        if (ev instanceof EntityDamageByEntityEvent) {
            Entity d = ((EntityDamageByEntityEvent) ev).getDamager();
            Player atacante = d instanceof Player ? (Player) d : d instanceof Projectile && ((Projectile) d).getShooter() instanceof Player ? (Player) ((Projectile) d).getShooter() : null;
            if (atacante != null) {
                if (pa.fantasmas.contains(atacante.getUniqueId())) { ev.setCancelled(true); return; }
                Partida.Equipo ea = pa.equipoDe.get(atacante.getUniqueId()), ev2 = pa.equipoDe.get(p.getUniqueId());
                if (ea != null && ea == ev2 && atacante != p) { ev.setCancelled(true); return; }
                pa.golpe(p, atacante);
            }
            if (d instanceof TNTPrimed || d instanceof Fireball) ev.setDamage(Math.min(ev.getDamage(), 4));
        }
        if (ev.getFinalDamage() >= p.getHealth()) {
            ev.setCancelled(true);
            pa.morir(p, false);
        }
    }

    @EventHandler
    public void hambre(FoodLevelChangeEvent ev) { ev.setCancelled(true); }

    @EventHandler
    public void clima(WeatherChangeEvent ev) { if (ev.toWeatherState()) ev.setCancelled(true); }

    @EventHandler
    public void criaturas(CreatureSpawnEvent ev) {
        if (ev.getSpawnReason() != CreatureSpawnEvent.SpawnReason.CUSTOM) ev.setCancelled(true);
    }

    @EventHandler(ignoreCancelled = true)
    public void colocar(BlockPlaceEvent ev) {
        Player p = ev.getPlayer();
        Partida pa = partidaDe.get(p.getUniqueId());
        if (pa == null || pa.fase != Partida.Fase.JUGANDO || pa.fantasmas.contains(p.getUniqueId())) {
            if (p.getGameMode() != GameMode.CREATIVE) ev.setCancelled(true);
            return;
        }
        Block b = ev.getBlock();
        if (pa instanceof Bedwars) {
            Bedwars bw = (Bedwars) pa;
            if (!bw.puedeColocar(b)) { ev.setCancelled(true); p.sendMessage(T.aquiNo()); return; }
            if (b.getType() == Material.TNT) {   // la TNT se enciende sola
                b.setType(Material.AIR);
                TNTPrimed t = b.getWorld().spawn(b.getLocation().add(0.5, 0, 0.5), TNTPrimed.class);
                t.setFuseTicks(52);
                return;
            }
            bw.colocado(b);
        }
    }

    @EventHandler(ignoreCancelled = true)
    public void romper(BlockBreakEvent ev) {
        Player p = ev.getPlayer();
        Partida pa = partidaDe.get(p.getUniqueId());
        if (pa == null || pa.fase != Partida.Fase.JUGANDO || pa.fantasmas.contains(p.getUniqueId())) {
            if (p.getGameMode() != GameMode.CREATIVE) ev.setCancelled(true);
            return;
        }
        Block b = ev.getBlock();
        if (pa instanceof Bedwars) {
            Bedwars bw = (Bedwars) pa;
            if (b.getType() == Material.BED_BLOCK) { ev.setCancelled(true); bw.romperCama(p, b); return; }
            if (!bw.esColocado(b)) { ev.setCancelled(true); p.sendMessage(T.soloColocados()); return; }
            bw.quitado(b);
        }
    }

    @EventHandler
    public void explosion(EntityExplodeEvent ev) {
        Partida pa = null;
        for (Partida p : partidas) if (Math.abs(ev.getLocation().getX() - p.ox) < 500 && ev.getLocation().getWorld() == p.w) pa = p;
        if (!(pa instanceof Bedwars)) { ev.blockList().clear(); return; }
        Bedwars bw = (Bedwars) pa;
        boolean bola = ev.getEntity() instanceof Fireball;
        ev.blockList().removeIf(b -> !bw.esColocado(b) || b.getType() == Material.STAINED_GLASS || b.getType() == Material.OBSIDIAN
                || b.getType() == Material.BED_BLOCK || (bola && b.getType() == Material.ENDER_STONE));
        for (Block b : ev.blockList()) bw.quitado(b);
        ev.setYield(0);
    }

    @EventHandler
    public void tirar(PlayerDropItemEvent ev) {
        Partida pa = partidaDe.get(ev.getPlayer().getUniqueId());
        Material m = ev.getItemDrop().getItemStack().getType();
        if (pa == null || pa.fase != Partida.Fase.JUGANDO || m == Material.PAPER || m == Material.BED || m == Material.COMPASS
                || m.name().endsWith("_SWORD") && pa instanceof Bedwars && m == Material.WOOD_SWORD) ev.setCancelled(true);
    }

    @EventHandler
    public void recoger(PlayerPickupItemEvent ev) {
        Partida pa = partidaDe.get(ev.getPlayer().getUniqueId());
        if (pa == null || pa.fase != Partida.Fase.JUGANDO || pa.fantasmas.contains(ev.getPlayer().getUniqueId())) ev.setCancelled(true);
    }

    @EventHandler(priority = EventPriority.HIGH)
    public void usar(PlayerInteractEvent ev) {
        Player p = ev.getPlayer();
        ItemStack i = ev.getItem();
        if (ev.getAction() != Action.RIGHT_CLICK_AIR && ev.getAction() != Action.RIGHT_CLICK_BLOCK) return;
        if (AUTH && sinLogin.contains(p.getUniqueId())) { ev.setCancelled(true); return; }
        Partida pa = partidaDe.get(p.getUniqueId());
        if (i != null && i.hasItemMeta() && i.getItemMeta().getDisplayName() != null) {
            String n = i.getItemMeta().getDisplayName();
            if (n.equals(T.brujula())) { ev.setCancelled(true); abrirMenu(p); return; }
            if (n.equals(T.volver())) { ev.setCancelled(true); alLobby(p); return; }
            if (n.equals(T.jugarOtra())) { ev.setCancelled(true); if (pa != null) jugar(p, pa.modo); return; }
        }
        if (pa != null && pa.fantasmas.contains(p.getUniqueId())) { ev.setCancelled(true); return; }
        if (pa instanceof Bedwars && pa.fase == Partida.Fase.JUGANDO && i != null && i.getType() == Material.FIREBALL) {
            ev.setCancelled(true);
            U.quitar(p, Material.FIREBALL, 1);
            Fireball f = p.launchProjectile(Fireball.class);
            f.setYield(2.5f);
            f.setIsIncendiary(false);
            f.setVelocity(p.getLocation().getDirection().multiply(1.2));
        }
        if (ev.getClickedBlock() != null && ev.getClickedBlock().getType() == Material.BED_BLOCK) ev.setCancelled(true);
    }

    @EventHandler
    public void npc(PlayerInteractEntityEvent ev) {
        if (!(ev.getRightClicked() instanceof Villager)) return;
        ev.setCancelled(true);
        Player p = ev.getPlayer();
        Villager v = (Villager) ev.getRightClicked();
        Partida pa = partidaDe.get(p.getUniqueId());
        if (pa instanceof Bedwars && pa.fase == Partida.Fase.JUGANDO && !pa.fantasmas.contains(p.getUniqueId())) {
            String nombre = v.getCustomName();
            if (nombre == null) {   // estilo hologramas: mirar el texto que tiene encima
                for (Entity e : v.getNearbyEntities(0.5, 3, 0.5)) if (e.getCustomName() != null && e.getCustomName().contains("§b")) nombre = e.getCustomName();
            }
            if (nombre != null && (nombre.equals(T.mejorasHolo()) || U.limpio(nombre).contains("UPGRADES") || U.limpio(nombre).contains("MEJORAS")))
                Tienda.abrirMejoras(p, (Bedwars) pa);
            else Tienda.abrir(p, (Bedwars) pa, "quick");
            return;
        }
        if (pa == null) {   // NPC del lobby
            boolean bw = v.getLocation().getX() > 0;
            abrirModos(p, bw);
        }
    }

    @EventHandler
    public void clicMenu(InventoryClickEvent ev) {
        if (!(ev.getWhoClicked() instanceof Player)) return;
        Player p = (Player) ev.getWhoClicked();
        String titulo = ev.getView().getTopInventory().getTitle();
        Partida pa = partidaDe.get(p.getUniqueId());
        boolean arriba = ev.getRawSlot() < ev.getView().getTopInventory().getSize();
        if (titulo.equals(T.menu())) {
            ev.setCancelled(true);
            if (ev.getRawSlot() == 11) abrirModos(p, true);
            if (ev.getRawSlot() == 15) abrirModos(p, false);
            return;
        }
        if (titulo.equals("Bed Wars") || titulo.equals("BedWars") || titulo.equals("SkyWars")) {
            ev.setCancelled(true);
            ItemStack i = ev.getCurrentItem();
            if (!arriba || i == null || !i.hasItemMeta() || i.getItemMeta().getLore() == null) return;
            List<String> lore = i.getItemMeta().getLore();
            String id = U.limpio(lore.get(lore.size() - 1));
            p.closeInventory();
            jugar(p, id);
            return;
        }
        if (pa instanceof Bedwars && (Tienda.catDeTitulo(titulo) != null)) {
            ev.setCancelled(true);
            if (arriba) Tienda.clic(p, (Bedwars) pa, titulo, ev.getRawSlot(), ev.getCurrentItem());
            return;
        }
        if (pa instanceof Bedwars && titulo.equals(T.mejorasTitulo())) {
            ev.setCancelled(true);
            if (arriba) Tienda.clicMejoras(p, (Bedwars) pa, ev.getRawSlot());
            return;
        }
        if (pa == null && p.getGameMode() != GameMode.CREATIVE) ev.setCancelled(true);
        if (pa instanceof Bedwars && ev.getSlotType() == org.bukkit.event.inventory.InventoryType.SlotType.ARMOR) ev.setCancelled(true);
    }

    @EventHandler
    public void chat(AsyncPlayerChatEvent ev) {
        Player p = ev.getPlayer();
        if (AUTH && sinLogin.contains(p.getUniqueId())) { ev.setCancelled(true); return; }
        Partida pa = partidaDe.get(p.getUniqueId());
        ev.getRecipients().clear();
        if (pa == null) {
            for (Player o : Bukkit.getOnlinePlayers()) if (!partidaDe.containsKey(o.getUniqueId())) ev.getRecipients().add(o);
            ev.setFormat("§7%1$s§7: %2$s");
            return;
        }
        Partida.Equipo e = pa.equipoDe.get(p.getUniqueId());
        boolean equipo = pa.fase == Partida.Fase.JUGANDO && pa.tamEquipo > 1 && e != null;
        for (Player o : pa.online()) if (!equipo || pa.equipoDe.get(o.getUniqueId()) == e) ev.getRecipients().add(o);
        String pre = e == null ? "" : e.color + "[" + T.t(e.en, e.es).toUpperCase() + "] ";
        ev.setFormat((equipo ? T.t("§9[TEAM] ", "§9[EQUIPO] ") : "") + pre + "%1$s§f: %2$s");
    }

    // ---------------------------------------------------------------- comandos ---
    @Override
    public boolean onCommand(CommandSender s, Command cmd, String label, String[] a) {
        if (!(s instanceof Player)) {
            if (cmd.getName().equals("arena") && a.length >= 2 && a[0].equals("min")) { MIN = Integer.parseInt(a[1]); s.sendMessage("min=" + MIN); }
            if (cmd.getName().equals("arena") && a.length >= 2) consola(s, a);
            return true;
        }
        Player p = (Player) s;
        String n = cmd.getName();
        if (n.equals("register")) {
            if (!AUTH) return true;
            if (claves.containsKey(p.getName().toLowerCase())) { p.sendMessage(T.inicia()); return true; }
            if (a.length < 2 || !a[0].equals(a[1])) { p.sendMessage(T.registrate()); return true; }
            claves.put(p.getName().toLowerCase(), a[0]);
            sinLogin.remove(p.getUniqueId());
            p.sendMessage(T.registrado());
            return true;
        }
        if (n.equals("login")) {
            if (!AUTH || !sinLogin.contains(p.getUniqueId())) { if (label.equalsIgnoreCase("l")) alLobby(p); return true; }
            String c = claves.get(p.getName().toLowerCase());
            if (c == null) { p.sendMessage(T.registrate()); return true; }
            if (a.length < 1 || !c.equals(a[0])) { p.sendMessage(T.claveMal()); return true; }
            sinLogin.remove(p.getUniqueId());
            p.sendMessage(T.logueado());
            return true;
        }
        if (AUTH && sinLogin.contains(p.getUniqueId())) return true;
        switch (n) {
            case "play":
                if (a.length < 1) { p.sendMessage(T.modoDesconocido()); return true; }
                jugar(p, a[0]);
                return true;
            case "lobby":
                alLobby(p);
                return true;
            case "shout":
                Partida pa = partidaDe.get(p.getUniqueId());
                if (pa != null) pa.todos(T.t("§6[SHOUT] ", "§6[GRITO] ") + pa.nombre(p) + "§f: " + String.join(" ", a));
                return true;
            case "party":
                party(p, a);
                return true;
            case "arena":
                if (a.length >= 2 && a[0].equals("min")) { MIN = Integer.parseInt(a[1]); p.sendMessage("min=" + MIN); }
                if (a.length >= 1 && a[0].equals("empezar")) {
                    Partida x = partidaDe.get(p.getUniqueId());
                    if (x != null && x.fase != Partida.Fase.JUGANDO) { x.fase = Partida.Fase.CUENTA; x.cuenta = 3; }
                }
                return true;
            default:
                return true;
        }
    }

    /** Órdenes para las pruebas del bot (desde la consola o RCON). */
    void consola(CommandSender s, String[] a) {
        Player o = Bukkit.getPlayerExact(a[1]);
        if (o == null) { s.sendMessage("no está " + a[1]); return; }
        Partida x = partidaDe.get(o.getUniqueId());
        switch (a[0]) {
            case "centro": {   // arena centro <jugador> [dx dz]: al centro del mapa de su partida
                if (x == null) { s.sendMessage("no juega"); return; }
                double dx = a.length >= 4 ? Double.parseDouble(a[2]) : 0, dz = a.length >= 4 ? Double.parseDouble(a[3]) : 0;
                o.teleport(new Location(x.w, x.ox + 0.5 + dx, x.Y + 1, 0.5 + dz));
                s.sendMessage("ok " + o.getName() + " " + (x.ox + dx) + " " + (x.Y + 1) + " " + dz);
                return;
            }
            case "donde": {
                Location l = o.getLocation();
                s.sendMessage(String.format(java.util.Locale.ROOT, "%s %s %.2f %.2f %.2f vida=%.1f modo=%s partida=%s", o.getName(), l.getWorld().getName(), l.getX(), l.getY(), l.getZ(), o.getHealth(), o.getGameMode(), x == null ? "-" : x.ox + "," + x.Y));
                return;
            }
            case "vida": {
                o.setHealth(Math.min(20, Double.parseDouble(a[2])));
                s.sendMessage("ok");
                return;
            }
            case "bloque": {   // arena bloque <jugador> x y z material [dato]: bloque en su mundo, como si lo hubiera puesto alguien
                org.bukkit.block.Block bl = o.getWorld().getBlockAt(Integer.parseInt(a[2]), Integer.parseInt(a[3]), Integer.parseInt(a[4]));
                bl.setType(org.bukkit.Material.matchMaterial(a[5]));
                if (a.length >= 7) bl.setData(Byte.parseByte(a[6]));
                if (x instanceof Bedwars) ((Bedwars) x).colocado(bl);
                s.sendMessage("ok");
                return;
            }
            case "empujar": {   // arena empujar <jugador> vx vy vz
                o.setVelocity(new org.bukkit.util.Vector(Double.parseDouble(a[2]), Double.parseDouble(a[3]), Double.parseDouble(a[4])));
                s.sendMessage("ok");
                return;
            }
            case "plataforma": {   // arena plataforma <jugador> radio: suelo de piedra alrededor (para duelos)
                int r = Integer.parseInt(a[2]);
                Location l = o.getLocation();
                U.llenar(l.getWorld(), l.getBlockX() - r, l.getBlockY() - 1, l.getBlockZ() - r, l.getBlockX() + r, l.getBlockY() - 1, l.getBlockZ() + r, Material.STONE, 0);
                s.sendMessage("ok");
                return;
            }
            default:
                s.sendMessage("?");
        }
    }

    void party(Player p, String[] a) {
        if (a.length == 0) { p.sendMessage("§c/party invite <player> | accept <player> | leave | list"); return; }
        String sub = a[0].toLowerCase();
        UUID u = p.getUniqueId();
        if ((sub.equals("invite") || sub.equals("invitar")) && a.length >= 2 || (!Arrays.asList("accept", "aceptar", "leave", "salir", "list", "lista", "disband").contains(sub) && a.length == 1)) {
            Player o = Bukkit.getPlayerExact(a.length >= 2 ? a[1] : a[0]);
            if (o == null || o == p) { p.sendMessage(T.t("§cCouldn't find that player!", "§c¡No encuentro a ese jugador!")); return; }
            UUID l = lider.getOrDefault(u, u);
            grupos.computeIfAbsent(l, k -> new LinkedHashSet<>(Collections.singletonList(k)));
            lider.put(u, l);
            invitaciones.put(o.getUniqueId(), l);
            for (String line : T.invitado(p.getName()).split("\n")) o.sendMessage(line);
            p.sendMessage(T.t("§eYou invited §b" + o.getName() + " §eto the party! They have §c60 §eseconds to accept.", "§eHas invitado a §b" + o.getName() + " §ea la party"));
            return;
        }
        if (sub.equals("accept") || sub.equals("aceptar")) {
            UUID l = invitaciones.remove(u);
            Player lp = l == null ? null : Bukkit.getPlayer(l);
            if (lp == null) { p.sendMessage(T.t("§cYou don't have an invite!", "§c¡No tienes ninguna invitación!")); return; }
            salirParty(u);
            grupos.computeIfAbsent(l, k -> new LinkedHashSet<>(Collections.singletonList(k))).add(u);
            lider.put(u, l);
            lider.put(l, l);
            p.sendMessage(T.unidoParty(lp.getName()));
            for (UUID m : grupos.get(l)) {
                Player q = Bukkit.getPlayer(m);
                if (q != null && q != p) q.sendMessage(T.t("§b" + p.getName() + " §ejoined the party.", "§b" + p.getName() + " §ese ha unido a la party"));
            }
            return;
        }
        if (sub.equals("leave") || sub.equals("salir") || sub.equals("disband")) { salirParty(u); p.sendMessage(T.t("§eYou left the party.", "§eHas salido de la party")); return; }
        if (sub.equals("list") || sub.equals("lista")) {
            UUID l = lider.get(u);
            if (l == null) { p.sendMessage(T.t("§cYou are not in a party!", "§c¡No estás en una party!")); return; }
            StringBuilder sb = new StringBuilder(T.t("§eParty Leader: §b", "§eLíder: §b") + Bukkit.getOfflinePlayer(l).getName() + T.t(" §eMembers: ", " §eMiembros: "));
            for (UUID m : grupos.get(l)) sb.append("§b").append(Bukkit.getOfflinePlayer(m).getName()).append(" ");
            p.sendMessage(sb.toString());
        }
    }

    void salirParty(UUID u) {
        UUID l = lider.remove(u);
        if (l == null) return;
        Set<UUID> g = grupos.get(l);
        if (g == null) return;
        g.remove(u);
        if (l.equals(u) || g.size() <= 1) {
            for (UUID m : g) lider.remove(m);
            grupos.remove(l);
        }
    }
}
