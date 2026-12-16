package com.pilotopc.movil.nucleo;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

/**
 * Lo que las páginas pueden pedir a la app por el puente «PilotoApp» (sin Android: la actividad solo lo envuelve
 * en métodos @JavascriptInterface, y las pruebas lo llaman igual).
 *
 * <p>Las dos páginas comparten origen (la pasarela), así que el permiso se decide por la página que está a la vista:
 * el lanzador (/_app/…, archivos de la APK) puede vincular, elegir y olvidar PC; la interfaz del PC (el resto, que
 * llega del PC) solo lo suyo: su llave, voz, descargas, portapapeles… y volver al lanzador.
 */
public final class Acciones {

    /** Lo que solo sabe hacer el teléfono. Se llama desde el hilo del puente (no el de la interfaz). */
    public interface Nativo {
        void escanear(String id);

        void desbloquear();

        void actualizar();

        void pantallaCompleta(boolean si, boolean horizontal);

        void mantenerEncendida(boolean si);

        String leerPortapapeles();

        void copiar(String texto);

        void descargar(String url, String nombre);

        void escuchar(String id);

        void pararEscucha();

        void hablar(String texto);

        void callar();

        boolean huella();

        /** El móvil tiene huella o algún bloqueo de pantalla. */
        boolean huellaPosible();

        /** Cambiar la huella (al quitarla, la app pide la huella antes). */
        void ponerHuella(boolean si);

        boolean avisos();

        boolean avisosPermitidos();

        void ponerAvisos(boolean si);

        String version();

        int versionCode();

        /** «Manejar el móvil desde el PC»: {fase, detalle, pc, nombre, toques, android}. */
        String espejoEstado();

        /** Pedir a Android permiso para compartir la pantalla con el PC que está abierto. */
        void espejoEmpezar();

        void espejoParar();

        /** Abrir Ajustes › Accesibilidad (para activar las «manos»). */
        void espejoAccesibilidad();

        /** Abrir la información de la app (Android 13+: «Permitir ajustes restringidos»). */
        void espejoInfoApp();
    }

    public static final Set<String> DEL_LANZADOR = Collections.unmodifiableSet(new HashSet<>(Arrays.asList(
            "estado", "version", "vincular", "escanear", "buscarEnWifi", "vincularCodigo", "anadir", "conectar",
            "reintentar", "verLista", "olvidar", "desbloquear", "actualizar", "encender")));

    public static final Set<String> DE_LA_INTERFAZ = Collections.unmodifiableSet(new HashSet<>(Arrays.asList(
            "config", "llaveRechazada", "cambiarPc", "olvidarEste", "pantallaCompleta", "mantenerEncendida",
            "ajustesApp", "cambiarAjusteApp", "actualizar", "leerPortapapeles", "copiar", "descargar", "escuchar",
            "pararEscucha", "hablar", "callar", "escanear", "version", "espejoEstado", "espejoEmpezar", "espejoParar",
            "espejoAccesibilidad", "espejoInfoApp")));

    private final Controlador c;
    private final Pasarela pasarela;
    private final Nativo n;

    public Acciones(Controlador c, Pasarela pasarela, Nativo n) {
        this.c = c;
        this.pasarela = pasarela;
        this.n = n;
    }

    /** ¿Puede la página con esta ruta («/_app/index.html», «/»…) llamar a este método? */
    public static boolean permitido(String metodo, String ruta) {
        if (ruta == null) return false;
        return esLanzador(ruta) ? DEL_LANZADOR.contains(metodo) : DE_LA_INTERFAZ.contains(metodo);
    }

    public static boolean esLanzador(String ruta) {
        return ruta.equals("/_app") || ruta.startsWith("/_app/");
    }

    // ----------------------------------------------------------------------- lanzador ----
    public String estado() {
        return c.estado();
    }

    public String version() {
        return n.version();
    }

    public void vincular(String texto) {
        if (texto != null) c.vincular(texto);
    }

    public void escanear(String id) {
        if (id != null && id.matches("[A-Za-z0-9_-]{1,40}")) n.escanear(id);
    }

    public void buscarEnWifi() {
        c.buscarEnWifi();
    }

    public void vincularCodigo(String base, String codigo) {
        if (base != null && codigo != null) c.vincularCodigo(base, codigo);
    }

    public void anadir() {
        c.anadir();
    }

    public void conectar(String pc) {
        if (pc != null) c.conectar(pc);
    }

    public void reintentar() {
        c.reintentar();
    }

    public void encender(String pc) {
        if (pc != null) c.encender(pc);
    }

    public void verLista() {
        c.verLista();
    }

    public void olvidar(String pc) {
        if (pc != null) c.olvidar(pc);
    }

    public void desbloquear() {
        if (c.bloqueado()) n.desbloquear();
    }

    public void actualizar() {
        n.actualizar();
    }

    // -------------------------------------------------------------- interfaz del PC ----
    /** {base:"", token, pc, nombre, ruta} o null (bloqueado, sin PC…). */
    public String config() {
        return c.config();
    }

    public void llaveRechazada() {
        c.llaveRechazada();
    }

    public void cambiarPc() {
        c.cambiarPc();
    }

    /** «Desvincular este dispositivo» desde la interfaz: olvidarlo también aquí. */
    public void olvidarEste() {
        PcGuardado p = c.actual();
        if (p != null) c.olvidar(p.pc);
    }

    public void pantallaCompleta(boolean si, boolean horizontal) {
        n.pantallaCompleta(si, horizontal);
    }

    public void mantenerEncendida(boolean si) {
        n.mantenerEncendida(si);
    }

    public String ajustesApp() {
        try {
            Buscador.Ruta r = c.ruta();
            JSONObject act = c.actualizacion();
            return new JSONObject().put("version", n.version()).put("versionCode", n.versionCode())
                    .put("huella", n.huella()).put("huellaPosible", n.huellaPosible())
                    .put("avisos", n.avisos()).put("avisosPermitidos", n.avisosPermitidos())
                    .put("pcs", c.pcs().size()).put("ruta", r == null ? "" : r.internet ? "internet" : "wifi")
                    .put("actualizacion", act == null ? JSONObject.NULL : act).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    public void cambiarAjusteApp(String clave, boolean valor) {
        if ("huella".equals(clave)) n.ponerHuella(valor);
        else if ("avisos".equals(clave)) n.ponerAvisos(valor);
    }

    public String leerPortapapeles() {
        String t = n.leerPortapapeles();
        return t == null ? "" : t;
    }

    public void copiar(String texto) {
        if (texto != null) n.copiar(texto);
    }

    /** Solo enlaces de la pasarela (el PC): el gestor de descargas los pide directamente al PC. */
    public void descargar(String url, String nombre) {
        if (url == null || !url.startsWith(pasarela.base() + "/") || pasarela.destino() == null) return;
        String directa = pasarela.haciaElPc(url);
        String limpio = nombre == null ? "" : nombre.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_").trim();
        n.descargar(directa, limpio.isEmpty() ? "archivo" : limpio);
    }

    public void escuchar(String id) {
        if (id != null && id.matches("[A-Za-z0-9_-]{1,40}")) n.escuchar(id);
    }

    public void pararEscucha() {
        n.pararEscucha();
    }

    public void hablar(String texto) {
        if (texto != null) n.hablar(texto.length() > 4000 ? texto.substring(0, 4000) : texto);
    }

    public void callar() {
        n.callar();
    }

    // -------------------------------------------------------- manejar el móvil ----
    public String espejoEstado() {
        return n.espejoEstado();
    }

    public void espejoEmpezar() {
        n.espejoEmpezar();
    }

    public void espejoParar() {
        n.espejoParar();
    }

    public void espejoAccesibilidad() {
        n.espejoAccesibilidad();
    }

    public void espejoInfoApp() {
        n.espejoInfoApp();
    }
}
