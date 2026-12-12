package arena;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import org.bukkit.Bukkit;
import org.bukkit.ChatColor;
import org.bukkit.Color;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.entity.Player;
import org.bukkit.scoreboard.DisplaySlot;
import org.bukkit.scoreboard.Objective;
import org.bukkit.scoreboard.Scoreboard;
import org.bukkit.scoreboard.Team;

/** Una partida (Bedwars o Skywars): jugadores, equipos, cuenta atrás, muertes, marcador y final. */
abstract class Partida {
    enum Fase { ESPERANDO, CUENTA, JUGANDO, FIN }

    static final class Equipo {
        final int n;
        final String en, es, letra;
        final ChatColor color;
        final int lana;
        final Color cuero;
        final Set<UUID> miembros = new LinkedHashSet<>();
        boolean cama = true, eliminado = false;
        Location spawn, gen, camaPie;
        org.bukkit.block.Block[] camaBloques;
        int afilado = 0, proteccion = 0, forja = 0;
        boolean curacion = false;

        Equipo(int n, String en, String es, ChatColor color, int lana, Color cuero) {
            this.n = n; this.en = en; this.es = es; this.color = color; this.lana = lana; this.cuero = cuero;
            this.letra = en.substring(0, 1);
        }

        String nombre() { return color + T.t(en, es); }
    }

    static final Object[][] COLORES = {
            {"Red", "Rojo", ChatColor.RED, 14, Color.RED}, {"Blue", "Azul", ChatColor.BLUE, 11, Color.BLUE},
            {"Green", "Verde", ChatColor.GREEN, 5, Color.LIME}, {"Yellow", "Amarillo", ChatColor.YELLOW, 4, Color.YELLOW},
            {"Aqua", "Celeste", ChatColor.AQUA, 3, Color.AQUA}, {"White", "Blanco", ChatColor.WHITE, 0, Color.WHITE},
            {"Pink", "Rosa", ChatColor.LIGHT_PURPLE, 6, Color.FUCHSIA}, {"Gray", "Gris", ChatColor.DARK_GRAY, 7, Color.GRAY}};

    final Arena arena;
    final int id;
    final String modo;
    final int nEquipos, tamEquipo;
    final World w;
    final int ox, Y = 64;
    final List<Equipo> equipos = new ArrayList<>();
    final Set<UUID> jugadores = new LinkedHashSet<>();
    final Set<UUID> fantasmas = new HashSet<>();            // muertos esperando reaparecer o eliminados
    final Set<UUID> eliminados = new HashSet<>();
    final Map<UUID, Equipo> equipoDe = new HashMap<>();
    final Map<UUID, int[]> stats = new HashMap<>();       // kills, finales, camas
    final Map<UUID, Object[]> ultimoGolpe = new HashMap<>();
    final Map<UUID, Scoreboard> tableros = new HashMap<>();
    Fase fase = Fase.ESPERANDO;
    int cuenta = -1, segundos = 0;

    Partida(Arena arena, int id, String modo, int nEquipos, int tamEquipo) {
        this.arena = arena; this.id = id; this.modo = modo; this.nEquipos = nEquipos; this.tamEquipo = tamEquipo;
        this.w = arena.juegos;
        this.ox = id * 1000;
        for (int i = 0; i < nEquipos; i++) {
            Object[] c = COLORES[i];
            equipos.add(new Equipo(i, (String) c[0], (String) c[1], (ChatColor) c[2], (Integer) c[3], (Color) c[4]));
        }
    }

    abstract boolean esBedwars();
    abstract void construir();
    abstract Location esperaDe(Player p);
    abstract void alEmpezar();
    abstract void alSegundo();
    abstract void alTick(int tick);
    abstract List<String> lineas(Player p);
    abstract String titulo();
    /** Tras morir: ¿reaparece? */
    abstract boolean reaparece(Player p);
    abstract void kit(Player p);

    int maximo() { return nEquipos * tamEquipo; }

    String servidor() { return (esBedwars() ? "bw" : "sw") + id; }

    List<Player> online() {
        List<Player> l = new ArrayList<>();
        for (UUID u : jugadores) {
            Player p = Bukkit.getPlayer(u);
            if (p != null) l.add(p);
        }
        return l;
    }

    void todos(String msg) { for (Player p : online()) p.sendMessage(msg); }

    void tituloTodos(String t, String s) { for (Player p : online()) p.sendTitle(t, s); }

    String nombre(Player p) {
        Equipo e = equipoDe.get(p.getUniqueId());
        return (e == null ? ChatColor.GRAY : e.color) + p.getName();
    }

    boolean cabe(int n) { return fase != Fase.JUGANDO && fase != Fase.FIN && jugadores.size() + n <= maximo(); }

    void unir(Player p) {
        jugadores.add(p.getUniqueId());
        stats.put(p.getUniqueId(), new int[3]);
        p.sendMessage(T.enviando(servidor()));
        U.limpiarJugador(p);
        p.setGameMode(GameMode.ADVENTURE);
        if (!esBedwars()) asignarEquipo(p);
        p.teleport(esperaDe(p));
        p.getInventory().setItem(8, U.item(Material.BED, 1, 0, T.volver()));
        todos(T.seUne(p.getName(), jugadores.size(), maximo()));
        if (fase == Fase.ESPERANDO && jugadores.size() >= Math.min(Arena.MIN, maximo())) {
            fase = Fase.CUENTA;
            cuenta = jugadores.size() >= maximo() ? 5 : Arena.CUENTA;
        } else if (fase == Fase.CUENTA && jugadores.size() >= maximo()) cuenta = Math.min(cuenta, 5);
    }

    void asignarEquipo(Player p) {
        if (equipoDe.containsKey(p.getUniqueId())) return;
        // los de la misma party, juntos
        Equipo mejor = null;
        UUID lider = arena.liderDe(p.getUniqueId());
        if (lider != null) {
            for (UUID m : arena.grupo(lider)) {
                Equipo e = equipoDe.get(m);
                if (e != null && e.miembros.size() < tamEquipo) { mejor = e; break; }
            }
        }
        if (mejor == null) {
            for (Equipo e : equipos) {   // primero equipos con hueco, empezando por los vacíos para repartir
                if (e.miembros.size() < tamEquipo && (mejor == null || e.miembros.size() < mejor.miembros.size())) mejor = e;
            }
        }
        if (mejor == null) return;
        mejor.miembros.add(p.getUniqueId());
        equipoDe.put(p.getUniqueId(), mejor);
    }

    void salir(Player p) {
        UUID u = p.getUniqueId();
        if (!jugadores.remove(u)) return;
        Equipo e = equipoDe.get(u);
        if (fase == Fase.JUGANDO && e != null && !eliminados.contains(u)) {
            todos(T.seVa(p.getName()));
            eliminados.add(u);
            comprobarEquipo(e);
            comprobarFin();
        }
        if (fase != Fase.JUGANDO && e != null) {
            e.miembros.remove(u);
            equipoDe.remove(u);
        }
        fantasmas.remove(u);
        tableros.remove(u);
        if (fase == Fase.CUENTA && jugadores.size() < Math.min(Arena.MIN, maximo())) {
            fase = Fase.ESPERANDO;
            cuenta = -1;
            todos(T.faltan());
        }
        if (jugadores.isEmpty()) arena.quitar(this);
    }

    void segundo() {
        if (fase == Fase.CUENTA) {
            if (cuenta <= 5 || cuenta % 10 == 0) {
                todos(T.empiezaEn(cuenta));
                if (cuenta <= 5) tituloTodos("§c" + cuenta, "");
            }
            if (--cuenta <= 0) empezar();
        } else if (fase == Fase.JUGANDO) {
            segundos++;
            alSegundo();
        }
        for (Player p : online()) marcador(p);
    }

    void empezar() {
        fase = Fase.JUGANDO;
        for (Player p : online()) asignarEquipo(p);
        for (Equipo e : equipos) if (e.miembros.isEmpty()) { e.eliminado = true; e.cama = false; }
        alEmpezar();
    }

    void prepararTablero(Player p) {
        Scoreboard b = tableros.get(p.getUniqueId());
        if (b == null) {
            b = Bukkit.getScoreboardManager().getNewScoreboard();
            tableros.put(p.getUniqueId(), b);
        }
        for (Equipo e : equipos) {
            Team t = b.getTeam("e" + e.n);
            if (t == null) {
                t = b.registerNewTeam("e" + e.n);
                t.setPrefix(e.color + (esBedwars() ? e.letra + " " : ""));
            }
            for (UUID m : e.miembros) {
                Player o = Bukkit.getPlayer(m);
                if (o != null && !t.hasEntry(o.getName())) t.addEntry(o.getName());
            }
        }
        if (p.getScoreboard() != b) p.setScoreboard(b);
    }

    void marcador(Player p) {
        prepararTablero(p);
        Scoreboard b = tableros.get(p.getUniqueId());
        Objective o = b.getObjective("lado");
        if (o != null) o.unregister();
        o = b.registerNewObjective("lado", "dummy");
        o.setDisplayName(titulo());
        o.setDisplaySlot(DisplaySlot.SIDEBAR);
        List<String> l = lineas(p);
        Set<String> usadas = new HashSet<>();
        int score = l.size();
        int blanco = 0;
        for (String s : l) {
            String x = s.isEmpty() ? "§" + Integer.toHexString(blanco++ % 16) + "§r" : s;
            while (usadas.contains(x)) x += "§r";
            if (x.length() > 40) x = x.substring(0, 40);
            usadas.add(x);
            o.getScore(x).setScore(score--);
        }
    }

    List<String> lineasEspera() {
        List<String> l = new ArrayList<>();
        l.add("");
        l.add(T.t("§fMap: §aPrueba", "§fMapa: §aPrueba"));
        l.add(T.t("§fPlayers: §a", "§fJugadores: §a") + jugadores.size() + "/" + maximo());
        l.add("");
        l.add(fase == Fase.CUENTA ? T.t("§fStarting in §a" + cuenta + "s", "§fEmpieza en §a" + cuenta + "s") : T.t("§fWaiting...", "§fEsperando..."));
        l.add("");
        l.add("§eserver.arena");
        return l;
    }

    // ------------------------------------------------------------------ muertes ---
    void golpe(Player victima, Player atacante) {
        if (atacante != null && atacante != victima) ultimoGolpe.put(victima.getUniqueId(), new Object[]{atacante.getUniqueId(), System.currentTimeMillis()});
    }

    Player asesinoDe(Player v) {
        Object[] g = ultimoGolpe.remove(v.getUniqueId());
        if (g == null || System.currentTimeMillis() - (Long) g[1] > 10000) return null;
        return Bukkit.getPlayer((UUID) g[0]);
    }

    /** Muerte «falsa» (sin pantalla de muerte), como en los servidores de minijuegos. */
    void morir(Player p, boolean vacio) {
        if (fase != Fase.JUGANDO || fantasmas.contains(p.getUniqueId())) return;
        Player k = asesinoDe(p);
        boolean final_ = !reaparece(p);
        String msg = k != null ? (vacio ? T.alVacioPor(nombre(p), nombre(k)) : T.asesinado(nombre(p), nombre(k)))
                : (vacio ? T.alVacio(nombre(p)) : T.murio(nombre(p)));
        if (final_) msg += T.finalKill();
        todos(msg);
        if (k != null) {
            int[] s = stats.get(k.getUniqueId());
            if (s != null) { s[0]++; if (final_) s[1]++; }
            if (esBedwars()) pasarRecursos(p, k);
        }
        fantasma(p);
        if (final_) {
            eliminados.add(p.getUniqueId());
            p.sendTitle(T.muerto(), esBedwars() ? "" : T.t("§7You are now a spectator!", "§7Ahora eres espectador"));
            if (!esBedwars()) p.sendMessage(T.eliminado());
            p.getInventory().setItem(7, U.item(Material.PAPER, 1, 0, T.jugarOtra()));
            p.getInventory().setItem(8, U.item(Material.BED, 1, 0, T.volver()));
            Equipo e = equipoDe.get(p.getUniqueId());
            if (e != null) comprobarEquipo(e);
            comprobarFin();
        } else {
            final UUID u = p.getUniqueId();
            p.sendTitle(T.muerto(), T.reapareces(5));
            for (int i = 4; i >= 1; i--) {
                final int s = i;
                Bukkit.getScheduler().runTaskLater(arena, () -> {
                    Player q = Bukkit.getPlayer(u);
                    if (q != null && fantasmas.contains(u) && fase == Fase.JUGANDO) q.sendTitle(T.muerto(), T.reapareces(s));
                }, 20L * (5 - i));
            }
            Bukkit.getScheduler().runTaskLater(arena, () -> {
                Player q = Bukkit.getPlayer(u);
                if (q != null && fantasmas.contains(u) && fase == Fase.JUGANDO) reaparecer(q);
            }, 100L);
        }
    }

    void pasarRecursos(Player v, Player k) {
        for (Material m : new Material[]{Material.IRON_INGOT, Material.GOLD_INGOT, Material.DIAMOND, Material.EMERALD}) {
            int n = U.contar(v, m);
            if (n > 0) {
                k.getInventory().addItem(new org.bukkit.inventory.ItemStack(m, n));
                k.sendMessage(T.t("§f+" + n + " " + m.name(), "§f+" + n + " " + m.name()));
            }
        }
    }

    void fantasma(Player p) {
        fantasmas.add(p.getUniqueId());
        U.limpiarJugador(p);
        p.setGameMode(GameMode.ADVENTURE);
        p.setAllowFlight(true);
        p.setFlying(true);
        p.teleport(new Location(w, ox + 0.5, Y + 25, 0.5));
        for (Player o : Bukkit.getOnlinePlayers()) if (o != p) o.hidePlayer(p);
    }

    void reaparecer(Player p) {
        fantasmas.remove(p.getUniqueId());
        U.limpiarJugador(p);
        p.setGameMode(GameMode.SURVIVAL);
        Equipo e = equipoDe.get(p.getUniqueId());
        if (e != null && e.spawn != null) p.teleport(e.spawn);
        kit(p);
        p.sendTitle(T.t("§a§lRESPAWNED!", "§a§l¡HAS REAPARECIDO!"), "");
        p.sendMessage(T.reaparecido());
    }

    void comprobarEquipo(Equipo e) {
        if (e.eliminado || (e.cama && esBedwars())) return;
        for (UUID m : e.miembros) if (jugadores.contains(m) && !eliminados.contains(m)) return;
        e.eliminado = true;
        e.cama = false;
        todos("");
        todos(T.eliminadoEq(e.nombre()));
        todos("");
    }

    void comprobarFin() {
        if (fase != Fase.JUGANDO) return;
        List<Equipo> vivos = new ArrayList<>();
        for (Equipo e : equipos) {
            boolean alguno = false;
            for (UUID m : e.miembros) if (jugadores.contains(m) && !eliminados.contains(m)) alguno = true;
            if (alguno) vivos.add(e);
        }
        if (vivos.size() <= 1) terminar(vivos.isEmpty() ? null : vivos.get(0));
    }

    void terminar(Equipo ganador) {
        if (fase == Fase.FIN) return;
        fase = Fase.FIN;
        todos("§a§l▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬");
        todos("                      " + (esBedwars() ? "§f§lBed Wars" : "§f§lSkyWars"));
        todos(ganador == null ? T.empate() : T.ganador(ganador.nombre()));
        UUID mejor = null;
        for (UUID u : jugadores) if (mejor == null || stats.get(u)[0] > stats.get(mejor)[0]) mejor = u;
        if (mejor != null && stats.get(mejor)[0] > 0)
            todos(T.t("§e§l1st Killer §7- ", "§e§l1.er asesino §7- ") + Bukkit.getOfflinePlayer(mejor).getName() + " §7- " + stats.get(mejor)[0]);
        todos("§a§l▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬");
        for (Player p : online()) {
            Equipo e = equipoDe.get(p.getUniqueId());
            boolean gana = ganador != null && e == ganador;
            p.sendTitle(gana ? T.victoria() : (ganador == null ? T.empate() : T.finPartida()), "");
            if (!fantasmas.contains(p.getUniqueId())) {
                p.getInventory().setItem(7, U.item(Material.PAPER, 1, 0, T.jugarOtra()));
                p.getInventory().setItem(8, U.item(Material.BED, 1, 0, T.volver()));
            }
            p.setAllowFlight(true);
        }
        Bukkit.getScheduler().runTaskLater(arena, () -> {
            for (Player p : online()) arena.alLobby(p);
            arena.quitar(this);
        }, 20L * Arena.FIN_SEGUNDOS);
    }

    boolean bloqueDeMapa(org.bukkit.block.Block b) { return true; }
}
