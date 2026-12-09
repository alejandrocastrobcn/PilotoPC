package com.pilotopc.movil.nucleo;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;

import java.io.BufferedInputStream;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;

/** La pasarela contra un «PC» de imitación hecho a mano (para controlar cada byte de la respuesta). */
public class PasarelaTest {

    private static final String SECRETO = "secreto-de-prueba-0123456789";

    private PcFalso pc;
    private Pasarela pasarela;
    private final List<String> sinConexion = new CopyOnWriteArrayList<>();
    private final Map<String, byte[]> archivos = new ConcurrentHashMap<>();

    @Before
    public void arrancar() throws IOException {
        pc = new PcFalso();
        archivos.put("index.html", "<p>lanzador</p>".getBytes(StandardCharsets.UTF_8));
        archivos.put("js/app.js", "console.log(1)".getBytes(StandardCharsets.UTF_8));
        pasarela = new Pasarela(0, SECRETO, ruta -> {
            byte[] b = archivos.get(ruta);
            return b == null ? null : new ByteArrayInputStream(b);
        }, (d, motivo) -> sinConexion.add(d.toString()), null);
        pasarela.destino(Pasarela.Destino.de("http://127.0.0.1:" + pc.puerto()));
    }

    @After
    public void parar() {
        pasarela.close();
        pc.close();
    }

    // ------------------------------------------------------------------------ utilidades ----
    private Socket cliente() throws IOException {
        Socket s = new Socket(InetAddress.getByName("127.0.0.1"), pasarela.puerto());
        s.setSoTimeout(5000);
        return s;
    }

    private static void enviar(Socket s, String texto) throws IOException {
        s.getOutputStream().write(texto.getBytes(StandardCharsets.ISO_8859_1));
        s.getOutputStream().flush();
    }

    private static String peticion(String metodo, String ruta, String... cabeceras) {
        StringBuilder b = new StringBuilder(metodo + " " + ruta + " HTTP/1.1\r\nHost: 127.0.0.1\r\nCookie: otra=1; "
                + Pasarela.GALLETA + "=" + SECRETO + "\r\n");
        for (String c : cabeceras) b.append(c).append("\r\n");
        return b.append("\r\n").toString();
    }

    /** Lee una respuesta entera (cabeceras + cuerpo según su longitud o sus trozos). */
    static final class Respuesta {
        Pasarela.Mensaje m;
        byte[] cuerpo;

        String texto() {
            return new String(cuerpo, StandardCharsets.UTF_8);
        }
    }

    private static Respuesta leer(InputStream in, boolean sinCuerpo) throws IOException {
        Respuesta r = new Respuesta();
        r.m = Pasarela.Mensaje.leer(in);
        assertNotNull("sin respuesta", r.m);
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        if (!sinCuerpo) {
            if (r.m.trozos()) {
                while (true) {
                    long tam = Long.parseLong(Pasarela.leerLinea(in).split(";")[0].trim(), 16);
                    if (tam == 0) {
                        while (!Pasarela.leerLinea(in).isEmpty()) { /* cola */ }
                        break;
                    }
                    for (long i = 0; i < tam; i++) b.write(in.read());
                    assertEquals("", Pasarela.leerLinea(in));
                }
            } else if (r.m.largo() >= 0) {
                for (long i = 0; i < r.m.largo(); i++) b.write(in.read());
            } else {
                int c;
                while ((c = in.read()) >= 0) b.write(c);
            }
        }
        r.cuerpo = b.toByteArray();
        return r;
    }

    private static Respuesta leer(InputStream in) throws IOException {
        return leer(in, false);
    }

    // --------------------------------------------------------------------------- pruebas ----
    @Test
    public void sinGalletaNoPasaNadie() throws IOException {
        try (Socket s = cliente()) {
            enviar(s, "GET /api/hola HTTP/1.1\r\nHost: x\r\n\r\n");
            Respuesta r = leer(new BufferedInputStream(s.getInputStream()));
            assertEquals(403, r.m.estado());
        }
        try (Socket s = cliente()) {
            enviar(s, "GET /api/hola HTTP/1.1\r\nHost: x\r\nCookie: " + Pasarela.GALLETA + "=" + SECRETO + "x\r\n\r\n");
            assertEquals(403, leer(new BufferedInputStream(s.getInputStream())).m.estado());
        }
        assertEquals("el PC ni se entera", 0, pc.conexiones.get());
    }

    @Test
    public void cambiaHostYOrigenYQuitaLaGalleta() throws IOException {
        try (Socket s = cliente()) {
            enviar(s, peticion("GET", "/eco", "Origin: http://127.0.0.1:" + pasarela.puerto(), "Authorization: Bearer abc"));
            Respuesta r = leer(new BufferedInputStream(s.getInputStream()));
            assertEquals(200, r.m.estado());
            String eco = r.texto();
            assertTrue(eco, eco.contains("Host: 127.0.0.1:" + pc.puerto() + "\n"));
            assertTrue(eco, eco.contains("Origin: http://127.0.0.1:" + pc.puerto() + "\n"));
            assertTrue("la llave llega tal cual", eco.contains("Authorization: Bearer abc\n"));
            assertTrue("las demás galletas siguen", eco.contains("Cookie: otra=1\n"));
            assertFalse("la galleta secreta no llega al PC", eco.contains(SECRETO));
        }
    }

    @Test
    public void mantieneLaConexionAbiertaEntrePeticiones() throws IOException {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            for (int i = 0; i < 5; i++) {
                String cuerpo = "{\"n\":" + i + "}";
                enviar(s, peticion("POST", "/eco", "Content-Type: application/json", "Content-Length: " + cuerpo.length()) + cuerpo);
                Respuesta r = leer(in);
                assertEquals(200, r.m.estado());
                assertTrue(r.texto(), r.texto().endsWith("\n\n" + cuerpo));
            }
        }
        assertEquals("una sola conexión con el PC para las cinco", 1, pc.conexiones.get());
    }

    @Test
    public void cuerposPorTrozosEnLosDosSentidos() throws IOException {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("POST", "/eco", "Transfer-Encoding: chunked") + "5\r\nhola \r\n6;x=1\r\nmundo!\r\n0\r\n\r\n");
            Respuesta r = leer(in);
            assertTrue(r.texto(), r.texto().endsWith("\n\nhola mundo!"));
            enviar(s, peticion("GET", "/trozos"));
            r = leer(in);
            assertTrue(r.m.trozos());
            assertEquals("primero-segundo", r.texto());
            enviar(s, peticion("GET", "/eco"));               // la conexión sigue sirviendo
            assertEquals(200, leer(in).m.estado());
        }
        assertEquals(1, pc.conexiones.get());
    }

    @Test
    public void respuestasSinCuerpo() throws IOException {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("HEAD", "/eco"));
            Respuesta r = leer(in, true);
            assertEquals(200, r.m.estado());
            assertTrue("anuncia la longitud pero no manda cuerpo", r.m.largo() > 0);
            enviar(s, peticion("GET", "/vacio"));
            assertEquals(204, leer(in, true).m.estado());
            enviar(s, peticion("GET", "/igual"));
            assertEquals(304, leer(in, true).m.estado());
            enviar(s, peticion("GET", "/eco"));
            Respuesta ultima = leer(in);
            assertEquals(200, ultima.m.estado());
            assertTrue(ultima.texto().startsWith("GET /eco"));
        }
    }

    @Test
    public void siElPcCerroLaConexionParadaSeRepite() throws Exception {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("GET", "/y-cierro"));
            assertEquals("adios", leer(in).texto());
            Thread.sleep(200);                                  // el PC ya ha cerrado su lado
            enviar(s, peticion("GET", "/eco"));
            Respuesta r = leer(in);
            assertEquals("la repite en una conexión nueva sin que se note", 200, r.m.estado());
            assertTrue(r.texto().startsWith("GET /eco"));
        }
        assertEquals(2, pc.conexiones.get());
    }

    @Test
    public void respuestaHastaElCierre() throws IOException {
        try (Socket s = cliente()) {
            enviar(s, peticion("GET", "/cierre"));
            Respuesta r = leer(new BufferedInputStream(s.getInputStream()));
            assertEquals("todo hasta que el PC cierra", r.texto());
        }
    }

    @Test
    public void cienContinuar() throws IOException {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("PUT", "/continua", "Expect: 100-continue", "Content-Length: 4"));
            assertEquals(100, Pasarela.Mensaje.leer(in).estado());
            enviar(s, "abcd");
            Respuesta r = leer(in);
            assertEquals(200, r.m.estado());
            assertEquals("recibido abcd", r.texto());
        }
    }

    @Test
    public void webSocketEnLosDosSentidos() throws IOException {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("GET", "/ws", "Upgrade: websocket", "Connection: Upgrade", "Sec-WebSocket-Key: x", "Sec-WebSocket-Version: 13"));
            Pasarela.Mensaje r = Pasarela.Mensaje.leer(in);
            assertEquals(101, r.estado());
            for (String t : new String[]{"hola", "pantalla", "x"}) {
                enviar(s, t + "\n");
                assertEquals(t.toUpperCase(), Pasarela.leerLinea(in));
            }
        }
    }

    @Test
    public void cambiarDeDestinoCortaLoAbierto() throws Exception {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("GET", "/ws", "Upgrade: websocket", "Connection: Upgrade"));
            assertEquals(101, Pasarela.Mensaje.leer(in).estado());
            PcFalso otro = new PcFalso();
            try {
                pasarela.destino(Pasarela.Destino.de("http://127.0.0.1:" + otro.puerto()));
                assertEquals("la interfaz ve el corte y vuelve a conectar", -1, in.read());
                try (Socket s2 = cliente()) {
                    enviar(s2, peticion("GET", "/eco"));
                    assertEquals(200, leer(new BufferedInputStream(s2.getInputStream())).m.estado());
                }
                assertEquals("lo nuevo va al destino nuevo", 1, otro.conexiones.get());
            } finally {
                otro.close();
            }
        }
    }

    @Test
    public void mismoDestinoNoCorta() throws IOException {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("GET", "/eco"));
            leer(in);
            pasarela.destino(Pasarela.Destino.de("http://127.0.0.1:" + pc.puerto() + "/"));
            enviar(s, peticion("GET", "/eco"));
            assertEquals(200, leer(in).m.estado());
        }
    }

    @Test
    public void sinPcDa502YAvisa() throws IOException {
        int libre;
        try (ServerSocket x = new ServerSocket(0)) {
            libre = x.getLocalPort();
        }
        pasarela.destino(Pasarela.Destino.de("http://127.0.0.1:" + libre));
        try (Socket s = cliente()) {
            enviar(s, peticion("GET", "/api/estado"));
            Respuesta r = leer(new BufferedInputStream(s.getInputStream()));
            assertEquals(502, r.m.estado());
            assertTrue(r.texto().contains("sin_conexion"));
        }
        assertEquals(1, sinConexion.size());
    }

    @Test
    public void sinDestinoLlevaAlLanzador() throws IOException {
        pasarela.destino(null);
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("GET", "/"));
            Respuesta r = leer(in);
            assertEquals(302, r.m.estado());
            assertEquals("/_app/", r.m.valor("Location"));
            enviar(s, peticion("GET", "/api/estado"));
            assertEquals(503, leer(in).m.estado());
            enviar(s, peticion("GET", "/_app/"));
            r = leer(in);
            assertEquals(200, r.m.estado());
            assertEquals("<p>lanzador</p>", r.texto());
            assertTrue(r.m.valor("Content-Type").startsWith("text/html"));
        }
    }

    @Test
    public void archivosDeLaApp() throws IOException {
        try (Socket s = cliente()) {
            InputStream in = new BufferedInputStream(s.getInputStream());
            enviar(s, peticion("GET", "/_app/js/app.js?v=2"));
            Respuesta r = leer(in);
            assertEquals(200, r.m.estado());
            assertEquals("console.log(1)", r.texto());
            assertTrue(r.m.valor("Content-Type").startsWith("text/javascript"));
            for (String malo : new String[]{"/_app/../secreto", "/_app/%2e%2e/secreto", "/_app/js/../../x", "/_app/nada.js", "/_app//etc"}) {
                enviar(s, peticion("GET", malo));
                assertEquals(malo, 404, leer(in).m.estado());
            }
            enviar(s, peticion("POST", "/_app/index.html", "Content-Length: 2") + "{}");
            assertEquals(405, leer(in).m.estado());
            enviar(s, peticion("HEAD", "/_app/index.html"));
            r = leer(in, true);
            assertEquals(200, r.m.estado());
            assertEquals(15, r.m.largo());
        }
        assertEquals("lo de la app no toca el PC", 0, pc.conexiones.get());
    }

    @Test
    public void peticionMalFormada() throws IOException {
        try (Socket s = cliente()) {
            enviar(s, "ESTO NO ES HTTP\r\n\r\n");
            assertEquals(400, leer(new BufferedInputStream(s.getInputStream())).m.estado());
        }
        try (Socket s = cliente()) {
            enviar(s, peticion("POST", "/eco", "Transfer-Encoding: chunked") + "zz\r\n");
            InputStream in = s.getInputStream();
            // el PC recibe la petición rota y la pasarela corta: no se queda colgada
            int c;
            while ((c = in.read()) >= 0) {
                assertTrue(c >= 0);
            }
        }
    }

    @Test
    public void destinos() {
        Pasarela.Destino d = Pasarela.Destino.de("https://abc-def.trycloudflare.com/");
        assertNotNull(d);
        assertTrue(d.tls);
        assertEquals(443, d.puerto);
        assertEquals("abc-def.trycloudflare.com", d.hostCabecera());
        assertEquals("https://abc-def.trycloudflare.com", d.origen());
        d = Pasarela.Destino.de("http://192.168.1.20:8765");
        assertEquals("192.168.1.20:8765", d.hostCabecera());
        assertEquals("http://192.168.1.20:8765", d.origen());
        d = Pasarela.Destino.de("http://[fe80::1]:8765/x");
        assertEquals("fe80::1", d.host);
        assertEquals("[fe80::1]:8765", d.hostCabecera());
        assertEquals(Pasarela.Destino.de("http://PC.local:80"), Pasarela.Destino.de("http://pc.local"));
        assertNull(Pasarela.Destino.de("ftp://x"));
        assertNull(Pasarela.Destino.de("http://usuario@x"));
        assertNull(Pasarela.Destino.de("http://x:99999"));
        assertNull(Pasarela.Destino.de("http://"));
        assertNull(Pasarela.Destino.de("http://a b"));
        assertNull(Pasarela.Destino.de(null));
    }

    @Test
    public void direccionParaElGestorDeDescargas() {
        String b = pasarela.base();
        assertEquals("http://127.0.0.1:" + pc.puerto() + "/api/archivos/bajar/xyz", pasarela.haciaElPc(b + "/api/archivos/bajar/xyz"));
        assertEquals("https://otra.web/x", pasarela.haciaElPc("https://otra.web/x"));
        assertTrue(pasarela.galleta().startsWith(Pasarela.GALLETA + "=" + SECRETO + ";"));
        assertTrue(pasarela.galleta().contains("HttpOnly"));
    }

    @Test
    public void puertoFijoSiEstaLibre() throws IOException {
        int p;
        try (ServerSocket x = new ServerSocket(0)) {
            p = x.getLocalPort();
        }
        try (Pasarela a = new Pasarela(p, SECRETO, null, null, null)) {
            assertEquals(p, a.puerto());
            try (Pasarela b = new Pasarela(p, SECRETO, null, null, null)) {
                assertTrue("si está ocupado, uno de los siguientes", b.puerto() > p && b.puerto() < p + 10);
            }
        }
    }

    // --------------------------------------------------------------------- el PC falso ----
    /** Un servidor HTTP/1.1 mínimo con respuestas fijas por ruta. */
    static final class PcFalso implements AutoCloseable {
        final ServerSocket ss;
        final AtomicInteger conexiones = new AtomicInteger();
        final List<Socket> abiertos = new ArrayList<>();

        PcFalso() throws IOException {
            ss = new ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"));
            Thread t = new Thread(() -> {
                while (!ss.isClosed()) {
                    try {
                        Socket s = ss.accept();
                        conexiones.incrementAndGet();
                        synchronized (abiertos) {
                            abiertos.add(s);
                        }
                        Thread h = new Thread(() -> atender(s));
                        h.setDaemon(true);
                        h.start();
                    } catch (IOException e) {
                        return;
                    }
                }
            });
            t.setDaemon(true);
            t.start();
        }

        int puerto() {
            return ss.getLocalPort();
        }

        private void atender(Socket s) {
            try {
                InputStream in = new BufferedInputStream(s.getInputStream());
                OutputStream out = s.getOutputStream();
                while (true) {
                    Pasarela.Mensaje m = Pasarela.Mensaje.leer(in);
                    if (m == null) return;
                    String ruta = m.primera.split(" ")[1];
                    if (ruta.equals("/continua")) {
                        if ("100-continue".equalsIgnoreCase(m.valor("Expect"))) {
                            out.write("HTTP/1.1 100 Continue\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1));
                            out.flush();
                        }
                        byte[] b = new byte[(int) m.largo()];
                        for (int i = 0; i < b.length; i++) b[i] = (byte) in.read();
                        responder(out, 200, "recibido " + new String(b, StandardCharsets.UTF_8), false);
                        continue;
                    }
                    byte[] cuerpo = leerCuerpo(m, in);
                    switch (ruta) {
                        case "/eco": {
                            StringBuilder b = new StringBuilder(m.primera).append('\n');
                            for (String[] c : m.campos) b.append(c[0]).append(": ").append(c[1]).append('\n');
                            b.append('\n').append(new String(cuerpo, StandardCharsets.UTF_8));
                            responder(out, 200, b.toString(), m.primera.startsWith("HEAD"));
                            break;
                        }
                        case "/trozos":
                            out.write(("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Type: text/plain\r\n\r\n"
                                    + "7\r\nprimero\r\n8\r\n-segundo\r\n0\r\nX-Cola: 1\r\n\r\n").getBytes(StandardCharsets.ISO_8859_1));
                            out.flush();
                            break;
                        case "/vacio":
                            out.write("HTTP/1.1 204 No Content\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1));
                            out.flush();
                            break;
                        case "/igual":
                            out.write("HTTP/1.1 304 Not Modified\r\nEtag: \"x\"\r\nContent-Length: 50\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1));
                            out.flush();
                            break;
                        case "/y-cierro":                         // responde bien y luego cierra sin avisar
                            responder(out, 200, "adios", false);
                            s.close();
                            return;
                        case "/cierre":
                            out.write("HTTP/1.1 200 OK\r\nConnection: close\r\n\r\ntodo hasta que el PC cierra".getBytes(StandardCharsets.UTF_8));
                            out.flush();
                            s.close();
                            return;
                        case "/ws": {
                            out.write("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1));
                            out.flush();
                            String l;
                            while ((l = Pasarela.leerLinea(in)) != null) {
                                out.write((l.toUpperCase() + "\n").getBytes(StandardCharsets.ISO_8859_1));
                                out.flush();
                            }
                            return;
                        }
                        default:
                            responder(out, 404, "no", false);
                    }
                }
            } catch (IOException e) {
                // fin
            } finally {
                try {
                    s.close();
                } catch (IOException e) {
                    // nada
                }
            }
        }

        private static byte[] leerCuerpo(Pasarela.Mensaje m, InputStream in) throws IOException {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            if (m.trozos()) {
                while (true) {
                    String l = Pasarela.leerLinea(in);
                    long tam;
                    try {
                        tam = Long.parseLong(l.split(";")[0].trim(), 16);
                    } catch (RuntimeException e) {
                        throw new IOException("trozo roto");
                    }
                    if (tam == 0) {
                        while (!Pasarela.leerLinea(in).isEmpty()) { /* cola */ }
                        break;
                    }
                    for (long i = 0; i < tam; i++) b.write(in.read());
                    Pasarela.leerLinea(in);
                }
            } else if (m.largo() > 0) {
                for (long i = 0; i < m.largo(); i++) b.write(in.read());
            }
            return b.toByteArray();
        }

        private static void responder(OutputStream out, int estado, String cuerpo, boolean sinCuerpo) throws IOException {
            byte[] c = cuerpo.getBytes(StandardCharsets.UTF_8);
            out.write(("HTTP/1.1 " + estado + " X\r\nContent-Type: text/plain\r\nContent-Length: " + c.length + "\r\n\r\n")
                    .getBytes(StandardCharsets.ISO_8859_1));
            if (!sinCuerpo) out.write(c);
            out.flush();
        }

        @Override
        public void close() {
            try {
                ss.close();
            } catch (IOException e) {
                // nada
            }
            synchronized (abiertos) {
                for (Socket s : abiertos) {
                    try {
                        s.close();
                    } catch (IOException e) {
                        // nada
                    }
                }
            }
        }
    }

    @Test
    public void tiposDeArchivo() {
        assertEquals("text/html; charset=utf-8", Pasarela.tipo("a/INDEX.HTML"));
        assertEquals("image/svg+xml", Pasarela.tipo("x.svg"));
        assertEquals("font/woff2", Pasarela.tipo("f.woff2"));
        assertEquals("application/octet-stream", Pasarela.tipo("x.bin"));
    }
}
