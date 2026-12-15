package com.pilotopc.movil.nucleo;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;

import java.io.IOException;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

/**
 * Encender el PC desde el móvil (Wake-on-LAN), sin PilotoPC de verdad: un «PC» de imitación que solo arranca su
 * servidor cuando le llega por UDP el paquete mágico con SU MAC, y el Controlador de la app que lo enciende y entra.
 */
public class EncenderTest {
    private static final String MAC = "00:11:22:33:44:55";
    private static final String PC = "pc-de-prueba";

    // ------------------------------------------------------------------ el PC apagado ----
    /** Escucha paquetes mágicos; al recibir el suyo, «arranca» (tras {@code msArranque}) su servidor web. */
    static final class PcApagado implements AutoCloseable {
        final DatagramSocket udp;
        final AtomicInteger paquetes = new AtomicInteger();
        final AtomicInteger buenos = new AtomicInteger();
        final int puertoWeb;
        volatile java.net.ServerSocket web;
        volatile boolean arrancar = true;
        volatile long msArranque = 1200;
        final Thread hilo;

        PcApagado() throws IOException {
            udp = new DatagramSocket(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0));
            try (java.net.ServerSocket s = new java.net.ServerSocket(0)) {
                puertoWeb = s.getLocalPort();                    // puerto libre para cuando «arranque»
            }
            hilo = new Thread(this::escuchar, "pc-apagado");
            hilo.setDaemon(true);
            hilo.start();
        }

        int puertoUdp() {
            return udp.getLocalPort();
        }

        String base() {
            return "http://127.0.0.1:" + puertoWeb;
        }

        private void escuchar() {
            byte[] b = new byte[512];
            while (!udp.isClosed()) {
                DatagramPacket d = new DatagramPacket(b, b.length);
                try {
                    udp.receive(d);
                } catch (IOException e) {
                    return;
                }
                paquetes.incrementAndGet();
                byte[] recibido = Arrays.copyOf(d.getData(), d.getLength());
                if (Arrays.equals(recibido, Despertador.paquete(MAC))) {
                    buenos.incrementAndGet();
                    if (arrancar && web == null) {
                        Thread t = new Thread(() -> {
                            try {
                                Thread.sleep(msArranque);
                                encender();
                            } catch (Exception e) {
                                throw new RuntimeException(e);
                            }
                        });
                        t.setDaemon(true);
                        t.start();
                        arrancar = false;
                    }
                }
            }
        }

        /** PilotoPC «abierto»: lo justo para que el móvil lo reconozca y entre. */
        synchronized void encender() throws IOException {
            if (web != null) return;
            java.net.ServerSocket h = new java.net.ServerSocket();
            h.setReuseAddress(true);
            h.bind(new InetSocketAddress("127.0.0.1", puertoWeb));
            web = h;
            Thread t = new Thread(() -> {
                while (!h.isClosed()) {
                    try (java.net.Socket so = h.accept()) {
                        atender(so);
                    } catch (IOException e) {
                        // conexión rota o servidor cerrado
                    }
                }
            }, "pc-web");
            t.setDaemon(true);
            t.start();
        }

        /** HTTP mínimo: una petición por conexión, solo GET. */
        private void atender(java.net.Socket so) throws IOException {
            java.io.BufferedReader r = new java.io.BufferedReader(new java.io.InputStreamReader(so.getInputStream(), StandardCharsets.UTF_8));
            String linea = r.readLine();
            if (linea == null) return;
            for (String h = r.readLine(); h != null && !h.isEmpty(); h = r.readLine()) {
                // cabeceras: no hacen falta
            }
            String ruta = linea.split(" ")[1].split("\\?")[0];
            String json;
            int estado = 200;
            if (ruta.equals("/api/hola")) {
                json = "{\"app\":\"PilotoPC\",\"pc\":\"" + PC + "\",\"version\":\"2.1.0\"}";
            } else if (ruta.equals("/api/sesion")) {
                json = "{\"pc\":{\"nombre\":\"Torre\"}}";
            } else if (ruta.equals("/api/movil/cita")) {
                json = "{\"lan\":[\"" + base() + "/\"],\"encender\":[{\"mac\":\"" + MAC
                        + "\",\"difusion\":\"127.0.0.1\",\"ip\":\"127.0.0.1\",\"tipo\":\"cable\"}]}";
            } else {
                estado = 404;
                json = "{\"error\":\"no encontrado\"}";
            }
            byte[] b = json.getBytes(StandardCharsets.UTF_8);
            OutputStream o = so.getOutputStream();
            o.write(("HTTP/1.1 " + estado + (estado == 200 ? " OK" : " Not Found") + "\r\nContent-Type: application/json\r\n"
                    + "Content-Length: " + b.length + "\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            o.write(b);
            o.flush();
        }

        @Override
        public void close() {
            udp.close();
            if (web != null) {
                try {
                    web.close();
                } catch (IOException e) {
                    // ya cerrado
                }
            }
        }
    }

    // --------------------------------------------------------------- el teléfono falso ----
    final class Plat implements Controlador.Plataforma {
        volatile String almacen;
        volatile boolean wifi = true;
        final List<JSONObject> estados = Collections.synchronizedList(new ArrayList<>());
        final AtomicInteger abrirPc = new AtomicInteger();
        final AtomicInteger despertares = new AtomicInteger();

        public String leer() {
            return almacen;
        }

        public void guardar(String json) {
            almacen = json;
        }

        public void estado(String json) {
            try {
                estados.add(new JSONObject(json));
            } catch (Exception e) {
                throw new AssertionError(e);
            }
        }

        public void abrirPc() {
            abrirPc.incrementAndGet();
        }

        public void abrirLanzador() {
        }

        public boolean hayWifi() {
            return wifi;
        }

        public String nombreMovil() {
            return "Móvil";
        }

        public String modelo() {
            return "Pixel";
        }

        public boolean huellaActiva() {
            return false;
        }

        public int versionCode() {
            return 20100;
        }

        public void pcsCambiados(List<PcGuardado> pcs) {
        }

        public void log(String texto) {
            System.out.println("   · " + texto);
        }

        @Override
        public int despertar(List<Despertador.Tarjeta> t) {
            despertares.incrementAndGet();
            // al puerto del PC de imitación (los de verdad, 9 y 7, necesitan permisos en un PC)
            return Despertador.enviar(t, new int[]{pc.puertoUdp()}, 1, 0, null);
        }

        JSONObject ultimo() {
            synchronized (estados) {
                return estados.get(estados.size() - 1);
            }
        }
    }

    private PcApagado pc;
    private Plat plat;
    private Pasarela pasarela;
    private Controlador c;

    @Before
    public void montar() throws IOException {
        pc = new PcApagado();
        plat = new Plat();
        Buscador b = new Buscador(null);
        b.difusion = false;
        b.msWifi = 600;
        pasarela = new Pasarela(0, "secreto-de-prueba-0123456789", null, (d, m) -> { }, null);
        c = new Controlador(plat, pasarela, b);
        c.msReintento = 600000;                    // solo cuentan los reintentos de «encendiendo»
        c.msReintentoEncendiendo = 300;
        c.msRepetirPaquete = new long[]{400};
    }

    @After
    public void desmontar() {
        if (c != null) c.cerrar();
        if (pasarela != null) pasarela.close();
        if (pc != null) pc.close();
    }

    private PcGuardado guardado(boolean conTarjeta) {
        PcGuardado p = new PcGuardado(PC, "Torre", "llave", "movil-1", null,
                Collections.singletonList(pc.base() + "/"), null);
        if (conTarjeta) p.encender = new ArrayList<>(Collections.singletonList(new Despertador.Tarjeta(MAC, "127.0.0.1", "127.0.0.1", "cable")));
        plat.almacen = PcGuardado.json(Collections.singletonList(p));
        return p;
    }

    private static void esperar(String que, long ms, BooleanSupplier cond) throws InterruptedException {
        long fin = System.currentTimeMillis() + ms;
        while (!cond.getAsBoolean()) {
            if (System.currentTimeMillis() > fin) throw new AssertionError("Esperando: " + que);
            Thread.sleep(50);
        }
    }

    // ----------------------------------------------------------------------- pruebas ----
    @Test
    public void paqueteMagico() throws Exception {
        byte[] p = Despertador.paquete("00-11-22-33-44-55");
        assertEquals(102, p.length);
        for (int i = 0; i < 6; i++) assertEquals((byte) 0xFF, p[i]);
        byte[] mac = {0x00, 0x11, 0x22, 0x33, 0x44, 0x55};
        for (int r = 0; r < 16; r++) assertArrayEquals(mac, Arrays.copyOfRange(p, 6 + r * 6, 12 + r * 6));
        assertEquals("AA:BB:CC:DD:EE:FF", Despertador.normalizarMac("aabb.ccdd.eeff"));
        assertNull(Despertador.normalizarMac("00:00:00:00:00:00"));
        assertNull(Despertador.normalizarMac("FF:FF:FF:FF:FF:FF"));
        assertNull(Despertador.normalizarMac("00:11:22"));
        assertNull(Despertador.Tarjeta.de(new JSONObject().put("mac", "nada")));
        assertNull(Despertador.Tarjeta.de(new JSONObject().put("mac", MAC).put("difusion", "999.1.1.1")));
        assertEquals("255.255.255.255", Despertador.Tarjeta.de(new JSONObject().put("mac", MAC)).difusion);
    }

    @Test
    public void llegaPorUdp() throws Exception {
        pc.arrancar = false;
        List<Despertador.Tarjeta> t = Collections.singletonList(new Despertador.Tarjeta(MAC, "127.0.0.1", "", "cable"));
        int n = Despertador.enviar(t, new int[]{pc.puertoUdp()}, 2, 10, null);
        assertTrue("salieron " + n, n >= 2);
        esperar("dos paquetes buenos", 3000, () -> pc.buenos.get() >= 2);
    }

    @Test
    public void elPcGuardaSusTarjetas() throws Exception {
        PcGuardado p = guardado(true);
        PcGuardado q = PcGuardado.lista(PcGuardado.json(Collections.singletonList(p))).get(0);
        assertEquals(1, q.encender.size());
        assertEquals(MAC, q.encender.get(0).mac);
        assertTrue(q.publico().getBoolean("encender"));
        assertFalse(guardado(false).publico().getBoolean("encender"));
        // un almacén de la app 2.0 (sin «encender») sigue sirviendo
        PcGuardado viejo = PcGuardado.de(new JSONObject().put("pc", PC).put("token", "llave"));
        assertNotNull(viejo);
        assertTrue(viejo.encender.isEmpty());
    }

    @Test
    public void enciendeYEntra() throws Exception {
        guardado(true);
        c.arrancar();
        c.encender(PC);
        esperar("encendiendo", 2000, () -> "encendiendo".equals(plat.ultimo().optString("paso")));
        JSONObject e = plat.ultimo();
        assertEquals("buscando", e.getString("fase"));
        assertTrue(e.getLong("encendiendoDesde") > 0);
        esperar("el PC recibe el paquete y arranca", 5000, () -> pc.web != null);
        esperar("entra", 8000, () -> "conectado".equals(plat.ultimo().optString("fase")));
        assertEquals(1, plat.abrirPc.get());
        assertFalse(plat.ultimo().has("encendiendoDesde"));
        assertTrue("repite el paquete por si se pierde", plat.despertares.get() >= 2);
        assertNull("mientras arrancaba no salió ningún error", firstError());
    }

    private String firstError() {
        synchronized (plat.estados) {
            for (JSONObject o : plat.estados) if (o.has("error")) return o.toString();
        }
        return null;
    }

    @Test
    public void noSeEnciende() throws Exception {
        pc.arrancar = false;                        // BIOS sin activar: recibe el paquete pero no arranca
        guardado(true);
        c.msEncendiendo = 1500;
        c.arrancar();
        c.encender(PC);
        esperar("se rinde", 6000, () -> "error".equals(plat.ultimo().optString("fase")));
        assertEquals("no_enciende", plat.ultimo().getJSONObject("error").getString("codigo"));
        assertTrue(pc.buenos.get() >= 1);
    }

    @Test
    public void sinWifiNoLoIntenta() throws Exception {
        guardado(true);
        plat.wifi = false;
        c.arrancar();
        c.encender(PC);
        esperar("error", 2000, () -> plat.ultimo().has("error"));
        assertEquals("encender_wifi", plat.ultimo().getJSONObject("error").getString("codigo"));
        Thread.sleep(300);
        assertEquals(0, plat.despertares.get());
    }

    @Test
    public void sinTarjetasExplicaComoAprender() throws Exception {
        guardado(false);
        c.arrancar();
        c.encender(PC);
        esperar("error", 2000, () -> plat.ultimo().has("error"));
        assertEquals("sin_encender", plat.ultimo().getJSONObject("error").getString("codigo"));
        assertEquals(0, plat.despertares.get());
    }

    @Test
    public void cancelarVuelveALaLista() throws Exception {
        pc.arrancar = false;
        guardado(true);
        c.arrancar();
        c.encender(PC);
        esperar("encendiendo", 2000, () -> "encendiendo".equals(plat.ultimo().optString("paso")));
        c.verLista();
        assertEquals("lista", plat.ultimo().getString("fase"));
        int antes = plat.estados.size();
        Thread.sleep(900);                          // ningún reintento la saca de la lista
        assertEquals("lista", plat.ultimo().getString("fase"));
        assertTrue(plat.estados.size() - antes <= 1);
    }

    @Test
    public void aprendeLasTarjetasAlEntrar() throws Exception {
        pc.encender();                              // el PC ya está encendido
        guardado(false);
        c.arrancar();
        c.conectar(PC);
        esperar("entra", 8000, () -> "conectado".equals(plat.ultimo().optString("fase")));
        esperar("guarda las tarjetas", 5000, () -> plat.almacen != null && plat.almacen.contains(MAC));
        PcGuardado p = PcGuardado.lista(plat.almacen).get(0);
        assertEquals(MAC, p.encender.get(0).mac);
        esperar("el lanzador lo sabe", 3000, () -> plat.ultimo().optJSONArray("pcs").optJSONObject(0).optBoolean("encender"));
    }
}
