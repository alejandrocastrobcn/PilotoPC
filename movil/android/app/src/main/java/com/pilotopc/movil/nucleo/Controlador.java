package com.pilotopc.movil.nucleo;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * El cerebro de la app (sin Android, para poder probarlo entero fuera del teléfono):
 * qué PC hay vinculados, a cuál se entra, por dónde (WiFi o Internet), qué enseña el lanzador y cuándo
 * se pasa a la interfaz del PC. Al cambiar de red busca otro camino solo, sin sacar a nadie de lo que hacía.
 *
 * <p>Fases (lo que enseña el lanzador): bloqueado · vincular · manual · vinculando · lista · buscando · error ·
 * conectado.
 */
public final class Controlador {

    /** Lo que pone el teléfono (o las pruebas). Se llama desde hilos de fondo. */
    public interface Plataforma {
        /** El almacén (JSON de PcGuardado.json) ya descifrado; null si no hay. */
        String leer();

        void guardar(String json);

        /** El estado cambió: para el lanzador. */
        void estado(String json);

        /** Enseñar la interfaz del PC (pasarela + «/»). */
        void abrirPc();

        /** Enseñar el lanzador (pasarela + «/_app/»). */
        void abrirLanzador();

        boolean hayWifi();

        String nombreMovil();

        String modelo();

        /** ¿Pedir la huella al abrir? (y el aparato tiene bloqueo de pantalla) */
        boolean huellaActiva();

        int versionCode();

        /** Los PC vinculados cambiaron (para el servicio de avisos). */
        void pcsCambiados(List<PcGuardado> pcs);

        /** Mandar el paquete mágico por la WiFi (el teléfono ata el envío a la WiFi). Cuántos envíos salieron. */
        default int despertar(List<Despertador.Tarjeta> tarjetas) {
            return Despertador.enviar(tarjetas, null);
        }

        void log(String texto);
    }

    public static final String BLOQUEADO = "bloqueado", VINCULAR = "vincular", MANUAL = "manual", VINCULANDO = "vinculando",
            LISTA = "lista", BUSCANDO = "buscando", ERROR = "error", CONECTADO = "conectado";

    private final Plataforma plat;
    private final Pasarela pasarela;
    private final Buscador buscador;
    private final ScheduledExecutorService fondo;

    private final List<PcGuardado> pcs = new ArrayList<>();
    private String fase = VINCULAR;
    private PcGuardado actual;
    private Buscador.Ruta ruta;
    private String paso = "";
    private String errorCodigo;
    private String errorTexto;
    private String nombreVinculando = "";
    private List<Descubridor.Pc> encontrados = new ArrayList<>();
    private boolean buscandoWifi;
    private boolean bloqueado;
    private boolean enPc;
    private boolean reconectando;
    private JSONObject actualizacion;
    /** El PC que se está encendiendo (Wake-on-LAN) y desde cuándo: mientras, se reintenta entrar a menudo. */
    private String encendiendo;
    private long encendiendoDesde;
    /** Cada intención nueva (conectar, olvidar…) deja sin efecto lo que estuviera a medias. */
    private int gen;
    private ScheduledFuture<?> reintento;
    private ScheduledFuture<?> mejora;
    /** Pruebas: esperas más cortas. */
    public long msReintento = 20000;
    public long msMejora = 60000;
    /** Primera espera entre intentos al perder el camino (luego el doble, hasta 30 s). */
    public long msEspera = 3000;
    /** Cuánto se espera a que un PC recién encendido abra PilotoPC, y cada cuánto se mira entretanto. */
    public long msEncendiendo = 180000;
    public long msReintentoEncendiendo = 4000;
    /** Cuándo se repite el paquete mágico (por si se perdió alguno). */
    public long[] msRepetirPaquete = {6000, 20000};
    private static final java.util.Set<String> SIN_ARREGLO = new java.util.HashSet<>(java.util.Arrays.asList(
            "desvinculado", "remoto_off", "internet_off", "bloqueado"));

    public Controlador(Plataforma plat, Pasarela pasarela, Buscador buscador) {
        this.plat = plat;
        this.pasarela = pasarela;
        this.buscador = buscador;
        AtomicInteger n = new AtomicInteger();
        fondo = Executors.newScheduledThreadPool(3, r -> {
            Thread t = new Thread(r, "controlador-" + n.incrementAndGet());
            t.setDaemon(true);
            return t;
        });
    }

    // ------------------------------------------------------------------------ arranque ----
    /** Al abrir la app. */
    public synchronized void arrancar() {
        ++gen;
        cancelarTemporizadores();
        bloqueado = false;
        if (enPc) {
            enPc = false;
            plat.abrirLanzador();
        }
        pcs.clear();
        pcs.addAll(PcGuardado.lista(plat.leer()));
        plat.pcsCambiados(Collections.unmodifiableList(new ArrayList<>(pcs)));
        if (!pcs.isEmpty() && plat.huellaActiva()) {
            bloqueado = true;
            ponerFase(BLOQUEADO);
            return;
        }
        continuar();
    }

    private void continuar() {
        if (pcs.isEmpty()) {
            ponerFase(VINCULAR);
            return;
        }
        conectar(masReciente().pc);
    }

    /** La huella (o el PIN del móvil) fue bien. */
    public synchronized void desbloqueado() {
        if (!bloqueado) return;
        bloqueado = false;
        if (actual != null && ruta != null) {                        // ya estaba dentro: volver directo
            ponerFase(CONECTADO);
            enPc = true;
            plat.abrirPc();
            comprobarRutaEnFondo();
        } else {
            continuar();
        }
    }

    /** La app estuvo un rato en segundo plano: tapar la interfaz del PC hasta la huella. */
    public synchronized void bloquear() {
        if (bloqueado || pcs.isEmpty() || !plat.huellaActiva()) return;
        bloqueado = true;
        enPc = false;
        ponerFase(BLOQUEADO);
        plat.abrirLanzador();
    }

    public synchronized boolean bloqueado() {
        return bloqueado;
    }

    // ----------------------------------------------------------------------- vincular ----
    /** Texto leído del QR. */
    public synchronized void vincular(String texto) {
        if (bloqueado) return;                                     // sin la huella, nada
        Vinculo v;
        try {
            v = Vinculo.leer(texto);
        } catch (Vinculo.NoVale e) {
            error(VINCULAR, "qr", e.getMessage());
            return;
        }
        int g = ++gen;
        nombreVinculando = v.nombre;
        errorCodigo = errorTexto = null;
        ponerFase(VINCULANDO);
        fondo.execute(() -> {
            buscador.hayWifi = plat.hayWifi();
            try {
                PcGuardado p = buscador.vincular(v, plat.nombreMovil(), plat.modelo());
                vinculado(g, p);
            } catch (Buscador.Fallo f) {
                synchronized (this) {
                    if (g == gen) error(VINCULAR, f.codigo, f.getMessage());
                }
            }
        });
    }

    /** Sin cámara: un PC encontrado en la WiFi y el código corto que enseña su pantalla («ABCD-EFGH»). */
    public synchronized void vincularCodigo(String base, String codigo) {
        if (bloqueado) return;                                     // sin la huella, nada
        Descubridor.Pc elegido = null;
        for (Descubridor.Pc x : encontrados) if (x.base().equals(base)) elegido = x;
        if (elegido == null) {
            error(MANUAL, "otro", "Ese PC ya no aparece en la WiFi. Vuelve a buscar.");
            return;
        }
        Descubridor.Pc pc = elegido;
        int g = ++gen;
        nombreVinculando = pc.nombre;
        errorCodigo = errorTexto = null;
        ponerFase(VINCULANDO);
        fondo.execute(() -> {
            try {
                PcGuardado p = buscador.vincularCodigo(pc.base(), pc.id, pc.nombre, codigo, plat.nombreMovil(), plat.modelo());
                vinculado(g, p);
            } catch (Buscador.Fallo f) {
                synchronized (this) {
                    if (g == gen) error(MANUAL, f.codigo, f.getMessage());
                }
            }
        });
    }

    private void vinculado(int g, PcGuardado p) {
        synchronized (this) {
            if (g != gen) return;
            for (int i = pcs.size() - 1; i >= 0; i--) if (pcs.get(i).pc.equals(p.pc)) pcs.remove(i);
            pcs.add(0, p);
            guardar();
            plat.log("Vinculado con «" + p.nombre + "»");
            aplicarRuta(p, new Buscador.Ruta(p.ultimaRuta, Buscador.esInternet(p.ultimaRuta)));
        }
    }

    /** Busca PilotoPC en esta WiFi (para vincular con el código corto). */
    public synchronized void buscarEnWifi() {
        if (bloqueado) return;                                     // sin la huella, nada
        int g = ++gen;
        encontrados = new ArrayList<>();
        buscandoWifi = true;
        errorCodigo = errorTexto = null;
        ponerFase(MANUAL);
        fondo.execute(() -> {
            List<Descubridor.Pc> l = Descubridor.buscar(0);
            synchronized (this) {
                if (g != gen) return;
                // uno por PC (puede contestar por varias interfaces): mejor su IP de la red que la local
                java.util.Map<String, Descubridor.Pc> uno = new java.util.LinkedHashMap<>();
                for (Descubridor.Pc x : l) {
                    if (x.id.isEmpty()) continue;
                    Descubridor.Pc y = uno.get(x.id);
                    if (y == null || (y.base().contains("://127.") && !x.base().contains("://127."))) uno.put(x.id, x);
                }
                encontrados = new ArrayList<>(uno.values());
                buscandoWifi = false;
                emitir();
            }
        });
    }

    /** «Añadir otro PC». */
    public synchronized void anadir() {
        if (bloqueado) return;                                     // sin la huella, nada
        ++gen;
        errorCodigo = errorTexto = null;
        ponerFase(VINCULAR);
    }

    // ----------------------------------------------------------------------- conectar ----
    public synchronized void conectar(String pcId) {
        if (bloqueado) return;                                     // sin la huella, nada
        if (pcId != null && !pcId.equals(encendiendo)) encendiendo = null;
        conectarYa(pcId);
    }

    private void conectarYa(String pcId) {
        PcGuardado p = buscar(pcId);
        if (p == null) {
            continuar();
            return;
        }
        cancelarTemporizadores();
        int g = ++gen;
        if (actual != p) {
            ruta = null;
            enPc = false;
        }
        actual = p;
        errorCodigo = errorTexto = null;
        paso = encendiendo(p) ? "encendiendo" : plat.hayWifi() ? "wifi" : "internet";
        ponerFase(BUSCANDO);
        fondo.schedule(() -> {                                     // tras un rato sin WiFi: «buscando por Internet»
            synchronized (this) {
                if (g == gen && fase.equals(BUSCANDO) && paso.equals("wifi")) {
                    paso = "internet";
                    emitir();
                }
            }
        }, 2500, TimeUnit.MILLISECONDS);
        fondo.execute(() -> {
            buscador.hayWifi = plat.hayWifi();
            try {
                Buscador.Ruta r = buscador.buscar(p);
                synchronized (this) {
                    if (g != gen) return;
                    aplicarRuta(p, r);
                }
            } catch (Buscador.Fallo f) {
                synchronized (this) {
                    if (g != gen) return;
                    guardar();                                     // lo aprendido por el camino (IP nueva…)
                    if (encendiendo(p) && !f.codigo.equals("desvinculado") && !f.codigo.equals("bloqueado")) {
                        if (System.currentTimeMillis() - encendiendoDesde < msEncendiendo) {
                            errorCodigo = errorTexto = null;      // aún arrancando: no es un error todavía
                            paso = "encendiendo";
                            ponerFase(BUSCANDO);
                            reintento = fondo.schedule(() -> reintentarEncendiendo(g), msReintentoEncendiendo, TimeUnit.MILLISECONDS);
                            return;
                        }
                        encendiendo = null;
                        error(ERROR, "no_enciende", "No ha respondido. Comprueba que el PC tiene cable de red, que lo "
                                + "activaste en la BIOS y que Windows entra solo al arrancar (en el PC: Dispositivos › "
                                + "Encender el PC desde el móvil).");
                        return;
                    }
                    error(ERROR, f.codigo, f.getMessage());
                    if (!f.codigo.equals("desvinculado") && !f.codigo.equals("bloqueado")) {
                        reintento = fondo.schedule(() -> reintentarSiSigue(g), msReintento, TimeUnit.MILLISECONDS);
                    }
                }
            }
        });
    }

    private synchronized void reintentarEncendiendo(int g) {
        if (g == gen && fase.equals(BUSCANDO) && actual != null && encendiendo(actual) && !bloqueado) conectarYa(actual.pc);
    }

    private boolean encendiendo(PcGuardado p) {
        return p != null && p.pc.equals(encendiendo);
    }

    // ----------------------------------------------------------------------- encender ----
    /** Encender un PC apagado (Wake-on-LAN) desde la WiFi de casa y entrar en cuanto PilotoPC responda. */
    public synchronized void encender(String pcId) {
        if (bloqueado) return;                                     // sin la huella, nada
        PcGuardado p = buscar(pcId);
        if (p == null) return;
        cancelarTemporizadores();
        ++gen;
        actual = p;
        ruta = null;
        enPc = false;
        encendiendo = null;
        if (p.encender.isEmpty()) {
            error(ERROR, "sin_encender", "Este móvil aún no sabe encender «" + p.nombre + "». Entra una vez con el PC "
                    + "encendido (PilotoPC 2.1 o más nuevo) y así lo aprende.");
            return;
        }
        if (!plat.hayWifi()) {
            error(ERROR, "encender_wifi", "Conecta el móvil a la WiFi de casa: el PC solo se puede encender desde su "
                    + "misma red.");
            return;
        }
        encendiendo = p.pc;
        encendiendoDesde = System.currentTimeMillis();
        List<Despertador.Tarjeta> t = new ArrayList<>(p.encender);
        fondo.execute(() -> despertar(p, t));
        for (long ms : msRepetirPaquete) fondo.schedule(() -> despertar(p, t), ms, TimeUnit.MILLISECONDS);
        conectarYa(p.pc);
    }

    private void despertar(PcGuardado p, List<Despertador.Tarjeta> t) {
        synchronized (this) {
            if (!encendiendo(p)) return;
        }
        int n = plat.despertar(t);
        plat.log("Encender «" + p.nombre + "»: " + n + " paquetes mágicos");
    }

    private synchronized void reintentarSiSigue(int g) {
        if (g == gen && fase.equals(ERROR) && actual != null && !bloqueado) conectar(actual.pc);
    }

    public synchronized void reintentar() {
        if (bloqueado) return;                                     // sin la huella, nada
        if (actual != null) conectar(actual.pc);
        else continuar();
    }

    /** Ir al lanzador a elegir PC (desde la interfaz del PC, «Cambiar de PC»). */
    public synchronized void cambiarPc() {
        if (bloqueado) return;                                     // sin la huella, nada
        verLista();
        plat.abrirLanzador();
    }

    /** En el lanzador: dejar lo que se estaba haciendo y enseñar los PC vinculados. */
    public synchronized void verLista() {
        if (bloqueado) return;                                     // sin la huella, nada
        ++gen;
        cancelarTemporizadores();
        enPc = false;
        encendiendo = null;
        errorCodigo = errorTexto = null;
        ponerFase(pcs.isEmpty() ? VINCULAR : LISTA);
    }

    /** Olvidar un PC (este móvil deja de tener su llave). */
    public synchronized void olvidar(String pcId) {
        if (bloqueado) return;                                     // sin la huella, nada
        PcGuardado p = buscar(pcId);
        if (p == null) return;
        boolean dentro = enPc;
        pcs.remove(p);
        guardar();
        if (actual == p) {
            ++gen;
            cancelarTemporizadores();
            actual = null;
            ruta = null;
            enPc = false;
            pasarela.destino(null);
        }
        errorCodigo = errorTexto = null;
        if (!fase.equals(LISTA) || pcs.isEmpty()) ponerFase(pcs.isEmpty() ? VINCULAR : LISTA);
        else emitir();
        if (dentro) plat.abrirLanzador();                          // desde la interfaz del PC («Desvincular»)
    }

    private void aplicarRuta(PcGuardado p, Buscador.Ruta r) {
        if (encendiendo(p)) plat.log("«" + p.nombre + "» encendido en " + (System.currentTimeMillis() - encendiendoDesde) / 1000 + " s");
        encendiendo = null;
        actual = p;
        ruta = r;
        p.ultimoUso = System.currentTimeMillis();
        guardar();
        pasarela.destino(Pasarela.Destino.de(r.base));
        errorCodigo = errorTexto = null;
        ponerFase(CONECTADO);
        if (!bloqueado && !enPc) {
            enPc = true;
            plat.abrirPc();
        }
        int g = gen;
        fondo.execute(() -> ponerseAlDia(p, r, g));
        programarMejora();
    }

    // ------------------------------------------------------- cuando cambia la red ----
    /** La pasarela no llega al PC: buscar otro camino sin sacar a la persona de la interfaz. */
    public synchronized void sinConexion() {
        if (fase.equals(CONECTADO)) reconectarEnFondo();
    }

    /** La interfaz del PC recibió «auth», «remoto_off»… : mirar qué pasa y, si no tiene arreglo aquí, explicarlo. */
    public synchronized void llaveRechazada() {
        if (fase.equals(CONECTADO)) reconectarEnFondo();
    }

    /** El móvil cambió de red (WiFi ↔ datos, otra WiFi…). */
    public synchronized void redCambiada() {
        if (fase.equals(CONECTADO)) {
            comprobarRutaEnFondo();
        } else if (fase.equals(ERROR) && actual != null && !"desvinculado".equals(errorCodigo)) {
            conectar(actual.pc);
        }
    }

    private void comprobarRutaEnFondo() {
        PcGuardado p = actual;
        Buscador.Ruta r = ruta;
        int g = gen;
        if (p == null || r == null) return;
        fondo.execute(() -> {
            boolean wifi = plat.hayWifi();
            buscador.hayWifi = wifi;
            if (r.internet && wifi) {                                  // ¿se puede pasar a la WiFi?
                Buscador.Ruta w = buscador.wifi(p);
                if (w != null) {
                    cambiarRuta(g, p, w);
                    return;
                }
            }
            if (!Buscador.esElPc(r.base, p.pc, r.internet ? buscador.msInternet : buscador.msWifi)) {
                synchronized (this) {
                    if (g == gen) reconectarEnFondo();
                }
            }
        });
    }

    private void reconectarEnFondo() {
        if (reconectando || actual == null) return;
        reconectando = true;
        PcGuardado p = actual;
        int g = gen;
        fondo.execute(() -> {
            long espera = msEspera;
            int fallos = 0;
            try {
                while (true) {
                    synchronized (this) {
                        if (g != gen || !fase.equals(CONECTADO) || bloqueado) return;
                    }
                    buscador.hayWifi = plat.hayWifi();
                    try {
                        Buscador.Ruta r = buscador.buscar(p);
                        cambiarRuta(g, p, r);
                        return;
                    } catch (Buscador.Fallo f) {
                        plat.log("Sin camino al PC: " + f.getMessage());
                        fallos++;
                        // Sin arreglo desde aquí (o ya van unos cuantos intentos): salir y explicar qué pasa.
                        if (SIN_ARREGLO.contains(f.codigo) || fallos >= 3) {
                            synchronized (this) {
                                if (g != gen) return;
                                enPc = false;
                                guardar();
                                error(ERROR, f.codigo, f.getMessage());
                                plat.abrirLanzador();
                                if (!f.codigo.equals("desvinculado") && !f.codigo.equals("bloqueado")) {
                                    reintento = fondo.schedule(() -> reintentarSiSigue(g), msReintento, TimeUnit.MILLISECONDS);
                                }
                            }
                            return;
                        }
                    }
                    try {
                        Thread.sleep(espera);
                    } catch (InterruptedException e) {
                        return;
                    }
                    espera = Math.min(30000, espera * 2);
                }
            } finally {
                synchronized (this) {
                    reconectando = false;
                }
            }
        });
    }

    private void cambiarRuta(int g, PcGuardado p, Buscador.Ruta r) {
        synchronized (this) {
            if (g != gen || actual != p) return;
            boolean distinta = ruta == null || !ruta.base.equals(r.base);
            ruta = r;
            p.ultimoUso = System.currentTimeMillis();
            guardar();
            if (distinta) {
                plat.log("Nuevo camino: " + r);
                pasarela.destino(Pasarela.Destino.de(r.base));   // corta lo abierto: la interfaz vuelve a conectar sola
            }
            emitir();
            programarMejora();
        }
    }

    /** Por Internet y con WiFi: mirar de vez en cuando si ya se llega por la WiFi (más rápido). */
    private void programarMejora() {
        if (mejora != null) mejora.cancel(false);
        mejora = null;
        if (ruta == null || !ruta.internet) return;
        int g = gen;
        mejora = fondo.scheduleWithFixedDelay(() -> {
            PcGuardado p;
            synchronized (this) {
                if (g != gen || !fase.equals(CONECTADO) || ruta == null || !ruta.internet) return;
                p = actual;
            }
            if (!plat.hayWifi() || pasarela.tuberiasAbiertas() > 1) return;   // no cortar la pantalla remota
            buscador.hayWifi = true;
            Buscador.Ruta w = buscador.wifi(p);
            if (w != null) cambiarRuta(g, p, w);
        }, msMejora, msMejora, TimeUnit.MILLISECONDS);
    }

    /** Tras entrar: la cita al día (por si el PC cambió la clave) y si hay app nueva. */
    private void ponerseAlDia(PcGuardado p, Buscador.Ruta r, int g) {
        try {
            Http.Respuesta c = Http.pedir("GET", r.base + "/api/movil/cita", p.token, null, 8000, 10000);
            if (c.ok()) {
                JSONObject d = c.json();
                Cita nueva = Cita.de(d.optJSONObject("cita"));
                synchronized (this) {
                    boolean cambia = nueva != null && (p.cita == null || !p.cita.tema.equals(nueva.tema)
                            || !java.util.Arrays.equals(p.cita.clave, nueva.clave));
                    if (nueva != null) p.cita = nueva;
                    List<String> lan = Json.cadenas(d, "lan");
                    if (!lan.isEmpty()) {
                        p.lan = new ArrayList<>();
                        for (String u : lan) p.lan.add(Vinculo.sinBarra(u));
                    }
                    String tun = Json.cadena(d, "tun");
                    if (tun != null) p.tun = Vinculo.sinBarra(tun);
                    List<Despertador.Tarjeta> enc = Despertador.Tarjeta.lista(d.optJSONArray("encender"));
                    boolean aprende = p.encender.isEmpty() != enc.isEmpty();
                    if (!enc.isEmpty()) p.encender = enc;     // un PC antiguo no las manda: conservar las que hubiera
                    guardar();
                    if (aprende && g == gen) emitir();
                    if (cambia) plat.pcsCambiados(Collections.unmodifiableList(new ArrayList<>(pcs)));
                }
            }
            Http.Respuesta h = Http.pedir("GET", r.base + "/api/hola", null, null, 8000, 10000);
            JSONObject app = h.json().optJSONObject("app_android");
            synchronized (this) {
                if (app != null && app.optInt("versionCode", 0) > plat.versionCode()) {
                    actualizacion = new JSONObject().put("versionCode", app.optInt("versionCode"))
                            .put("versionName", Json.cadena(app, "versionName", "")).put("url", "/app.apk");
                } else {
                    actualizacion = null;
                }
                if (g == gen) emitir();
            }
        } catch (IOException | JSONException e) {
            plat.log("No pude ponerme al día con el PC: " + e.getMessage());
        }
    }

    // ------------------------------------------------------------ para la interfaz ----
    /** Para la interfaz del PC (puente «config»): la llave solo si se está dentro y desbloqueado. */
    public synchronized String config() {
        if (bloqueado || actual == null || ruta == null || !fase.equals(CONECTADO)) return null;
        try {
            return new JSONObject().put("base", "").put("token", actual.token).put("pc", actual.pc)
                    .put("nombre", actual.nombre).put("ruta", ruta.internet ? "internet" : "wifi").toString();
        } catch (JSONException e) {
            return null;
        }
    }

    public synchronized PcGuardado actual() {
        return actual;
    }

    public synchronized Buscador.Ruta ruta() {
        return ruta;
    }

    public synchronized List<PcGuardado> pcs() {
        return new ArrayList<>(pcs);
    }

    public synchronized String fase() {
        return fase;
    }

    public synchronized JSONObject actualizacion() {
        return actualizacion;
    }

    /** El estado para el lanzador. */
    public synchronized String estado() {
        try {
            JSONObject o = new JSONObject().put("fase", fase).put("paso", paso).put("bloqueado", bloqueado)
                    .put("buscandoWifi", buscandoWifi).put("vinculando", nombreVinculando);
            JSONArray l = new JSONArray();
            List<PcGuardado> orden = new ArrayList<>(pcs);
            orden.sort((a, b) -> Long.compare(b.ultimoUso, a.ultimoUso));
            for (PcGuardado p : orden) l.put(p.publico());
            o.put("pcs", l);
            if (actual != null) o.put("actual", actual.publico());
            if (ruta != null) o.put("ruta", ruta.internet ? "internet" : "wifi");
            if (errorCodigo != null) o.put("error", new JSONObject().put("codigo", errorCodigo).put("texto", errorTexto));
            if (encendiendo(actual)) o.put("encendiendoDesde", encendiendoDesde).put("encendiendoMs", msEncendiendo);
            JSONArray e = new JSONArray();
            for (Descubridor.Pc x : encontrados) e.put(new JSONObject().put("base", x.base()).put("nombre", x.nombre).put("pc", x.id));
            o.put("encontrados", e);
            if (actualizacion != null) o.put("actualizacion", actualizacion);
            return o.toString();
        } catch (JSONException ex) {
            throw new IllegalStateException(ex);
        }
    }

    // ---------------------------------------------------------------------- utilidades ----
    private void ponerFase(String f) {
        fase = f;
        if (!f.equals(BUSCANDO)) paso = "";
        if (!f.equals(MANUAL)) buscandoWifi = false;
        emitir();
    }

    private void error(String f, String codigo, String texto) {
        errorCodigo = codigo;
        errorTexto = texto;
        ponerFase(f);
    }

    private void emitir() {
        try {
            plat.estado(estado());
        } catch (RuntimeException e) {
            plat.log("Fallo al avisar al lanzador: " + e);
        }
    }

    private void guardar() {
        plat.guardar(PcGuardado.json(pcs));
        plat.pcsCambiados(Collections.unmodifiableList(new ArrayList<>(pcs)));
    }

    private PcGuardado buscar(String pcId) {
        for (PcGuardado p : pcs) if (p.pc.equals(pcId)) return p;
        return null;
    }

    private PcGuardado masReciente() {
        PcGuardado m = pcs.get(0);
        for (PcGuardado p : pcs) if (p.ultimoUso > m.ultimoUso) m = p;
        return m;
    }

    private void cancelarTemporizadores() {
        if (reintento != null) reintento.cancel(false);
        if (mejora != null) mejora.cancel(false);
        reintento = mejora = null;
    }

    public void cerrar() {
        fondo.shutdownNow();
        buscador.cerrar();
    }
}
