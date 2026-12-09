package com.pilotopc.movil.nucleo;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

import javax.net.ssl.SNIHostName;
import javax.net.ssl.SSLParameters;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

/**
 * La pasarela: un pequeño servidor en 127.0.0.1 dentro de la app que reenvía todo al PC.
 *
 * <p>Por qué: la interfaz del PC se abre en la WebView como {@code http://127.0.0.1:PUERTO/}. Esa dirección
 * cuenta como «contexto seguro» (es este mismo teléfono), así que el vídeo con WebCodecs, el portapapeles y
 * el micrófono funcionan también en la WiFi, donde el PC solo habla http. Además todo es del mismo origen (sin
 * CORS ni contenido mixto) y, si cambia la red (WiFi ↔ datos), la app solo cambia el destino: la interfaz
 * vuelve a conectar sola sin recargar.
 *
 * <p>Seguridad: solo escucha en 127.0.0.1 y exige una galleta secreta que solo conoce la WebView de la app,
 * así que otras apps del teléfono no pueden usarla. La llave del PC la pone la propia interfaz (cabecera
 * Authorization): la pasarela no la conoce ni la añade.
 *
 * <p>Reenvía HTTP/1.1 (con «keep-alive», cuerpos con longitud o por trozos) y WebSockets (tras el 101 los
 * bytes pasan tal cual). Cambia «Host» y «Origin» por los del PC (el túnel de Cloudflare enruta por «Host»).
 * Bajo {@code /_app/} sirve las pantallas propias de la app (el lanzador) desde sus archivos.
 *
 * <p>Java puro (sin Android) para poder probarla fuera del teléfono.
 */
public final class Pasarela implements Closeable {

    /** Archivos propios de la app (lo que va bajo /_app/). */
    public interface Archivos {
        /** null si no existe. */
        InputStream abrir(String ruta) throws IOException;
    }

    /** Avisos para la app (desde los hilos de la pasarela). */
    public interface Oyente {
        /** No se pudo llegar al PC con el destino actual: conviene buscar otro camino. */
        void sinConexion(Destino destino, String motivo);
    }

    /** A dónde se reenvía: «http://192.168.1.20:8765» (WiFi) o «https://xxx.trycloudflare.com» (túnel). */
    public static final class Destino {
        public final boolean tls;
        public final String host;
        public final int puerto;

        public Destino(boolean tls, String host, int puerto) {
            this.tls = tls;
            this.host = host;
            this.puerto = puerto;
        }

        /** Desde una dirección base; null si no vale. */
        public static Destino de(String base) {
            if (base == null) return null;
            String b = base.trim();
            boolean tls;
            if (b.startsWith("https://")) {
                tls = true;
                b = b.substring(8);
            } else if (b.startsWith("http://")) {
                tls = false;
                b = b.substring(7);
            } else {
                return null;
            }
            int barra = b.indexOf('/');
            if (barra >= 0) b = b.substring(0, barra);
            if (b.isEmpty() || b.indexOf('@') >= 0) return null;
            String host = b;
            int puerto = tls ? 443 : 80;
            if (b.startsWith("[")) {                       // IPv6: [::1]:8765
                int cierre = b.indexOf(']');
                if (cierre < 0) return null;
                host = b.substring(1, cierre);
                if (b.length() > cierre + 1) {
                    if (b.charAt(cierre + 1) != ':') return null;
                    puerto = entero(b.substring(cierre + 2));
                }
            } else {
                int dos = b.lastIndexOf(':');
                if (dos >= 0) {
                    host = b.substring(0, dos);
                    puerto = entero(b.substring(dos + 1));
                }
            }
            if (puerto <= 0 || puerto > 65535 || host.isEmpty()) return null;
            for (int i = 0; i < host.length(); i++) {
                char c = host.charAt(i);
                if (!(Character.isLetterOrDigit(c) || c == '.' || c == '-' || c == ':' || c == '_')) return null;
            }
            return new Destino(tls, host, puerto);
        }

        private static int entero(String s) {
            try {
                return Integer.parseInt(s);
            } catch (NumberFormatException e) {
                return -1;
            }
        }

        boolean puertoNormal() {
            return puerto == (tls ? 443 : 80);
        }

        /** Lo que va en la cabecera Host. */
        public String hostCabecera() {
            String h = host.indexOf(':') >= 0 ? "[" + host + "]" : host;
            return puertoNormal() ? h : h + ":" + puerto;
        }

        /** «https://host[:puerto]» (sin barra final). */
        public String origen() {
            return (tls ? "https://" : "http://") + hostCabecera();
        }

        @Override
        public boolean equals(Object o) {
            if (!(o instanceof Destino)) return false;
            Destino d = (Destino) o;
            return d.tls == tls && d.puerto == puerto && d.host.equalsIgnoreCase(host);
        }

        @Override
        public int hashCode() {
            return host.toLowerCase(Locale.ROOT).hashCode() * 31 + puerto + (tls ? 1 : 0);
        }

        @Override
        public String toString() {
            return origen();
        }
    }

    public static final String GALLETA = "pilotopc_pasarela";
    static final int MAX_CABECERA = 64 * 1024;
    private static final int CONECTAR_MS = 8000;
    /** Una conexión con el PC que lleva más que esto parada no se reutiliza (el PC suele cerrarlas a los 75 s). */
    private static final long PARADA_MAX_NS = 20_000_000_000L;

    private final ServerSocket servidor;
    private final String secreto;
    private final Archivos archivos;
    private final Oyente oyente;
    private final SSLSocketFactory tls;
    private final Set<Socket> abiertos = ConcurrentHashMap.newKeySet();
    private final ExecutorService hilos;
    private volatile Destino destino;
    private volatile boolean cerrada;
    private final AtomicInteger conexionesArriba = new AtomicInteger();
    private final AtomicInteger tuberias = new AtomicInteger();

    /**
     * @param puertoPreferido se prueba este y los 9 siguientes (para que la dirección, y con ella lo que la
     *                        interfaz guarda, sea siempre la misma); si están ocupados, uno cualquiera.
     * @param tls             null = el normal del sistema (comprueba el certificado y el nombre).
     */
    public Pasarela(int puertoPreferido, String secreto, Archivos archivos, Oyente oyente, SSLSocketFactory tls)
            throws IOException {
        if (secreto == null || secreto.length() < 16) throw new IllegalArgumentException("secreto corto");
        this.secreto = secreto;
        this.archivos = archivos;
        this.oyente = oyente;
        this.tls = tls != null ? tls : (SSLSocketFactory) SSLSocketFactory.getDefault();
        ServerSocket s = null;
        InetAddress local = InetAddress.getByName("127.0.0.1");
        for (int i = 0; i < 10 && s == null && puertoPreferido > 0; i++) {
            s = abrir(local, puertoPreferido + i);
        }
        if (s == null) s = abrir(local, 0);
        if (s == null) throw new IOException("no puedo abrir la pasarela");
        servidor = s;
        AtomicInteger n = new AtomicInteger();
        hilos = Executors.newCachedThreadPool(r -> {
            Thread t = new Thread(r, "pasarela-" + n.incrementAndGet());
            t.setDaemon(true);
            return t;
        });
        Thread aceptar = new Thread(this::aceptar, "pasarela");
        aceptar.setDaemon(true);
        aceptar.start();
    }

    private static ServerSocket abrir(InetAddress local, int puerto) {
        ServerSocket s = null;
        try {
            s = new ServerSocket();
            s.setReuseAddress(true);
            s.bind(new InetSocketAddress(local, puerto), 64);
            return s;
        } catch (IOException e) {
            cerrar(s);
            return null;
        }
    }

    public int puerto() {
        return servidor.getLocalPort();
    }

    /** «http://127.0.0.1:PUERTO» (sin barra final). */
    public String base() {
        return "http://127.0.0.1:" + puerto();
    }

    /** La galleta que hay que darle a la WebView (CookieManager) para esta dirección. */
    public String galleta() {
        return GALLETA + "=" + secreto + "; Path=/; HttpOnly; SameSite=Strict";
    }

    public Destino destino() {
        return destino;
    }

    /** WebSockets abiertos ahora (eventos, pantalla, sonido…). */
    public int tuberiasAbiertas() {
        return tuberias.get();
    }

    /** Cuántas conexiones al PC se han abierto desde el principio (para diagnóstico y pruebas). */
    public int conexionesAlPc() {
        return conexionesArriba.get();
    }

    /** Cambia a dónde se reenvía. Si cambia de verdad, corta lo abierto para que la interfaz reconecte ya. */
    public void destino(Destino nuevo) {
        Destino viejo = destino;
        destino = nuevo;
        if (viejo != null && !viejo.equals(nuevo)) cortar();
    }

    /** Corta todas las conexiones abiertas (la interfaz vuelve a conectar sola). */
    public void cortar() {
        for (Socket s : abiertos.toArray(new Socket[0])) cerrar(s);
    }

    /** Traduce una dirección de la pasarela a la del PC (para el gestor de descargas del sistema). */
    public String haciaElPc(String url) {
        Destino d = destino;
        if (url == null || d == null) return url;
        String b = base();
        if (url.startsWith(b + "/")) return d.origen() + url.substring(b.length());
        return url;
    }

    @Override
    public void close() {
        cerrada = true;
        cerrar(servidor);
        cortar();
        hilos.shutdownNow();
    }

    // ------------------------------------------------------------------------------ aceptar ----
    private void aceptar() {
        while (!cerrada) {
            Socket c;
            try {
                c = servidor.accept();
            } catch (IOException e) {
                if (cerrada) return;
                continue;
            }
            if (!c.getInetAddress().isLoopbackAddress()) {
                cerrar(c);
                continue;
            }
            abiertos.add(c);
            try {
                hilos.execute(() -> atender(c));
            } catch (RuntimeException e) {
                abiertos.remove(c);
                cerrar(c);
            }
        }
    }

    private void atender(Socket cliente) {
        Socket arriba = null;
        Destino conectado = null;
        long ultimoUso = 0;
        InputStream ai = null;
        OutputStream ao = null;
        try {
            cliente.setTcpNoDelay(true);
            InputStream ci = new BufferedInputStream(cliente.getInputStream(), 65536);
            OutputStream co = cliente.getOutputStream();
            while (!cerrada) {
                Mensaje pet;
                try {
                    pet = Mensaje.leer(ci);
                } catch (IOException e) {
                    if (e instanceof Malo) responder(co, 400, "text/plain; charset=utf-8", "Petición no válida", true);
                    return;
                }
                if (pet == null) return;
                String[] linea = pet.primera.split(" ", 3);
                if (linea.length != 3 || !linea[2].startsWith("HTTP/1.")) {
                    responder(co, 400, "text/plain; charset=utf-8", "Petición no válida", true);
                    return;
                }
                String metodo = linea[0];
                String ruta = linea[1];
                if (!galletaBuena(pet)) {
                    saltarCuerpo(pet, ci);
                    responder(co, 403, "text/plain; charset=utf-8", "Solo para la app PilotoPC", true);
                    return;
                }
                if (ruta.equals("/_app") || ruta.startsWith("/_app/") || ruta.startsWith("/_app?")) {
                    saltarCuerpo(pet, ci);
                    servirArchivo(metodo, ruta, co);
                    if (pet.cerrar()) return;
                    continue;
                }
                Destino d = destino;
                if (d == null) {
                    saltarCuerpo(pet, ci);
                    if (metodo.equals("GET") && (ruta.equals("/") || ruta.startsWith("/?") || ruta.startsWith("/#"))) {
                        redirigir(co, "/_app/");
                    } else {
                        responder(co, 503, "application/json", "{\"error\":\"Buscando tu PC…\",\"codigo\":\"sin_pc\"}", false);
                    }
                    if (pet.cerrar()) return;
                    continue;
                }
                // reescribir para el PC
                pet.poner("Host", d.hostCabecera());
                if (pet.valor("Origin") != null) pet.poner("Origin", d.origen());
                pet.quitarGalleta(GALLETA);
                pet.quitar("Proxy-Connection");
                boolean upgrade = pet.valor("Upgrade") != null;
                String espera = pet.valor("Expect");
                if (espera != null) {
                    // «Expect: 100-continue»: se lo contestamos aquí y el PC recibe la petición entera de una vez
                    pet.quitar("Expect");
                    if (espera.toLowerCase(Locale.ROOT).contains("100-continue")) {
                        co.write("HTTP/1.1 100 Continue\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1));
                        co.flush();
                    }
                }
                boolean conCuerpo = pet.trozos() || pet.largo() > 0;
                Mensaje resp = null;
                for (int intento = 0; intento < 2 && resp == null; intento++) {
                    boolean reutilizada = arriba != null && !arriba.isClosed() && d.equals(conectado)
                            && System.nanoTime() - ultimoUso < PARADA_MAX_NS;
                    if (!reutilizada) {
                        if (arriba != null) {
                            abiertos.remove(arriba);
                            cerrar(arriba);
                            arriba = null;
                        }
                        try {
                            arriba = conectar(d);
                        } catch (IOException e) {
                            if (intento == 0) saltarCuerpo(pet, ci);
                            responder(co, 502, "application/json",
                                    "{\"error\":\"No llego al PC\",\"codigo\":\"sin_conexion\"}", true);
                            avisarSinConexion(d, e);
                            return;
                        }
                        abiertos.add(arriba);
                        conectado = d;
                        ai = new BufferedInputStream(arriba.getInputStream(), 65536);
                        ao = arriba.getOutputStream();
                    }
                    try {
                        ao.write(pet.bytes());
                        if (!conCuerpo) ao.flush();
                    } catch (IOException e) {
                        if (reutilizada) {                       // el PC ya había cerrado esta conexión parada
                            cerrar(arriba);
                            continue;
                        }
                        throw e;
                    }
                    if (conCuerpo) {
                        copiarCuerpo(pet, ci, ao);
                        ao.flush();
                    }
                    try {
                        resp = Mensaje.leer(ai);
                        while (resp != null && resp.estado() >= 100 && resp.estado() < 200 && resp.estado() != 101) {
                            resp = Mensaje.leer(ai);       // 100 Continue, 103 Early Hints…: no hacen falta
                        }
                    } catch (IOException e) {
                        resp = null;
                    }
                    if (resp == null) {
                        cerrar(arriba);
                        // sin un solo byte de respuesta en una conexión que llevaba rato parada: el PC la había
                        // cerrado. Se repite en una nueva (solo si no llevaba cuerpo, que ya se ha gastado).
                        if (!reutilizada || conCuerpo) break;
                    }
                }
                if (resp == null) {
                    responder(co, 502, "application/json", "{\"error\":\"El PC cortó la conexión\",\"codigo\":\"cortado\"}", true);
                    return;
                }
                int estado = resp.estado();
                if (estado == 101 && upgrade) {
                    co.write(resp.bytes());
                    co.flush();
                    tuberia(cliente, ci, co, arriba, ai, ao);
                    return;
                }
                co.write(resp.bytes());
                boolean sinCuerpo = metodo.equals("HEAD") || estado == 204 || estado == 304;
                boolean hastaCierre = false;
                if (!sinCuerpo) {
                    if (resp.trozos()) {
                        copiarTrozos(ai, co);
                    } else if (resp.largo() >= 0) {
                        copiar(ai, co, resp.largo());
                    } else {
                        hastaCierre = true;
                        copiarTodo(ai, co);
                    }
                }
                co.flush();
                ultimoUso = System.nanoTime();
                if (hastaCierre || resp.cerrar() || pet.cerrar()) return;
            }
        } catch (IOException | RuntimeException e) {
            // el navegador o el PC cerró: normal (y un fallo raro no debe tumbar la pasarela)
        } finally {
            abiertos.remove(cliente);
            cerrar(cliente);
            if (arriba != null) {
                abiertos.remove(arriba);
                cerrar(arriba);
            }
        }
    }

    private Socket conectar(Destino d) throws IOException {
        Socket s = new Socket();
        try {
            s.connect(new InetSocketAddress(d.host, d.puerto), CONECTAR_MS);
            s.setTcpNoDelay(true);
            s.setKeepAlive(true);
            if (d.tls) {
                SSLSocket t = (SSLSocket) tls.createSocket(s, d.host, d.puerto, true);
                SSLParameters p = t.getSSLParameters();
                p.setEndpointIdentificationAlgorithm("HTTPS");     // comprueba que el certificado es del túnel
                if (!esIp(d.host)) p.setServerNames(Collections.singletonList(new SNIHostName(d.host)));
                t.setSSLParameters(p);
                t.setSoTimeout(CONECTAR_MS);
                t.startHandshake();
                t.setSoTimeout(0);
                s = t;
            }
            conexionesArriba.incrementAndGet();
            return s;
        } catch (IOException | RuntimeException e) {
            cerrar(s);
            throw e instanceof IOException ? (IOException) e : new IOException(e);
        }
    }

    static boolean esIp(String h) {
        if (h.indexOf(':') >= 0) return true;                       // IPv6
        for (int i = 0; i < h.length(); i++) {
            char c = h.charAt(i);
            if (c != '.' && (c < '0' || c > '9')) return false;
        }
        return true;
    }

    private void avisarSinConexion(Destino d, Exception e) {
        if (oyente == null) return;
        try {
            oyente.sinConexion(d, String.valueOf(e.getMessage()));
        } catch (RuntimeException ignorada) {
            // nada
        }
    }

    private boolean galletaBuena(Mensaje pet) {
        for (String[] c : pet.campos) {
            if (!c[0].equalsIgnoreCase("Cookie")) continue;
            for (String parte : c[1].split(";")) {
                String p = parte.trim();
                if (p.startsWith(GALLETA + "=")) {
                    byte[] a = p.substring(GALLETA.length() + 1).getBytes(StandardCharsets.UTF_8);
                    byte[] b = secreto.getBytes(StandardCharsets.UTF_8);
                    if (MessageDigest.isEqual(a, b)) return true;
                }
            }
        }
        return false;
    }

    // ------------------------------------------------------------------------ /_app/ ----
    private void servirArchivo(String metodo, String ruta, OutputStream co) throws IOException {
        if (!metodo.equals("GET") && !metodo.equals("HEAD")) {
            responder(co, 405, "text/plain; charset=utf-8", "No", false);
            return;
        }
        String r = ruta;
        int q = r.indexOf('?');
        if (q >= 0) r = r.substring(0, q);
        int h = r.indexOf('#');
        if (h >= 0) r = r.substring(0, h);
        r = r.equals("/_app") ? "" : r.substring("/_app/".length());
        r = descodificar(r);
        if (r.isEmpty() || r.endsWith("/")) r = r + "index.html";
        for (String parte : r.split("/")) {
            if (parte.equals("..") || parte.equals(".") || parte.isEmpty() || parte.indexOf('\\') >= 0 || parte.indexOf('\0') >= 0) {
                responder(co, 404, "text/plain; charset=utf-8", "No existe", false);
                return;
            }
        }
        InputStream in = archivos == null ? null : archivos.abrir(r);
        if (in == null) {
            responder(co, 404, "text/plain; charset=utf-8", "No existe", false);
            return;
        }
        byte[] datos;
        try {
            datos = leerTodo(in);
        } finally {
            in.close();
        }
        String cab = "HTTP/1.1 200 OK\r\nContent-Type: " + tipo(r) + "\r\nContent-Length: " + datos.length
                + "\r\nCache-Control: no-cache\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\n"
                + "Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                + "script-src 'self'; font-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'\r\n\r\n";
        co.write(cab.getBytes(StandardCharsets.ISO_8859_1));
        if (metodo.equals("GET")) co.write(datos);
        co.flush();
    }

    static String tipo(String ruta) {
        String r = ruta.toLowerCase(Locale.ROOT);
        if (r.endsWith(".html")) return "text/html; charset=utf-8";
        if (r.endsWith(".js") || r.endsWith(".mjs")) return "text/javascript; charset=utf-8";
        if (r.endsWith(".css")) return "text/css; charset=utf-8";
        if (r.endsWith(".svg")) return "image/svg+xml";
        if (r.endsWith(".png")) return "image/png";
        if (r.endsWith(".webp")) return "image/webp";
        if (r.endsWith(".woff2")) return "font/woff2";
        if (r.endsWith(".json")) return "application/json";
        if (r.endsWith(".ico")) return "image/x-icon";
        return "application/octet-stream";
    }

    private static String descodificar(String s) {
        if (s.indexOf('%') < 0) return s;
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '%' && i + 2 < s.length()) {
                int v = Character.digit(s.charAt(i + 1), 16) * 16 + Character.digit(s.charAt(i + 2), 16);
                if (v >= 0) {
                    b.write(v);
                    i += 2;
                    continue;
                }
            }
            byte[] x = String.valueOf(c).getBytes(StandardCharsets.UTF_8);
            b.write(x, 0, x.length);
        }
        return new String(b.toByteArray(), StandardCharsets.UTF_8);
    }

    // ------------------------------------------------------------------------- cuerpos ----
    private static void saltarCuerpo(Mensaje m, InputStream in) throws IOException {
        if (m.trozos()) copiarTrozos(in, null);
        else if (m.largo() > 0) copiar(in, null, m.largo());
    }

    private static void copiarCuerpo(Mensaje m, InputStream in, OutputStream out) throws IOException {
        if (m.trozos()) copiarTrozos(in, out);
        else if (m.largo() > 0) copiar(in, out, m.largo());
    }

    private static void copiar(InputStream in, OutputStream out, long n) throws IOException {
        byte[] b = new byte[65536];
        while (n > 0) {
            int r = in.read(b, 0, (int) Math.min(b.length, n));
            if (r < 0) throw new IOException("cortado a mitad");
            if (out != null) out.write(b, 0, r);
            n -= r;
        }
    }

    private static void copiarTodo(InputStream in, OutputStream out) throws IOException {
        byte[] b = new byte[65536];
        int r;
        while ((r = in.read(b)) >= 0) {
            out.write(b, 0, r);
            out.flush();
        }
    }

    /** Copia un cuerpo «chunked» tal cual (tamaños, trozos y cola). out = null → solo lo salta. */
    private static void copiarTrozos(InputStream in, OutputStream out) throws IOException {
        while (true) {
            String linea = leerLinea(in);
            if (linea == null) throw new IOException("cortado a mitad");
            if (out != null) out.write((linea + "\r\n").getBytes(StandardCharsets.ISO_8859_1));
            int pc = linea.indexOf(';');
            String num = (pc >= 0 ? linea.substring(0, pc) : linea).trim();
            long tam;
            try {
                tam = Long.parseLong(num, 16);
            } catch (NumberFormatException e) {
                throw new Malo();
            }
            if (tam < 0) throw new Malo();
            if (tam == 0) {
                while (true) {                                   // cola (trailers) hasta la línea vacía
                    String t = leerLinea(in);
                    if (t == null) throw new IOException("cortado a mitad");
                    if (out != null) out.write((t + "\r\n").getBytes(StandardCharsets.ISO_8859_1));
                    if (t.isEmpty()) return;
                }
            }
            copiar(in, out, tam);
            String fin = leerLinea(in);
            if (fin == null || !fin.isEmpty()) throw new Malo();
            if (out != null) {
                out.write('\r');
                out.write('\n');
                out.flush();
            }
        }
    }

    private void tuberia(Socket cliente, InputStream ci, OutputStream co, Socket arriba, InputStream ai, OutputStream ao) {
        tuberias.incrementAndGet();
        try {
            tuberiaDentro(cliente, ci, co, arriba, ai, ao);
        } finally {
            tuberias.decrementAndGet();
        }
    }

    private void tuberiaDentro(Socket cliente, InputStream ci, OutputStream co, Socket arriba, InputStream ai, OutputStream ao) {
        Thread subida = new Thread(() -> {
            try {
                copiarTodo(ci, ao);
            } catch (IOException e) {
                // fin
            } finally {
                cerrar(arriba);
                cerrar(cliente);
            }
        }, "pasarela-ws");
        subida.setDaemon(true);
        subida.start();
        try {
            copiarTodo(ai, co);
        } catch (IOException e) {
            // fin
        } finally {
            cerrar(arriba);
            cerrar(cliente);
        }
    }

    // ----------------------------------------------------------------------- respuestas ----
    private static void responder(OutputStream co, int estado, String tipo, String cuerpo, boolean cerrar) {
        try {
            byte[] c = cuerpo.getBytes(StandardCharsets.UTF_8);
            String cab = "HTTP/1.1 " + estado + " " + frase(estado) + "\r\nContent-Type: " + tipo + "\r\nContent-Length: "
                    + c.length + "\r\nCache-Control: no-store\r\n" + (cerrar ? "Connection: close\r\n" : "") + "\r\n";
            co.write(cab.getBytes(StandardCharsets.ISO_8859_1));
            co.write(c);
            co.flush();
        } catch (IOException e) {
            // ya cerrado
        }
    }

    private static void redirigir(OutputStream co, String a) throws IOException {
        String cab = "HTTP/1.1 302 Found\r\nLocation: " + a + "\r\nContent-Length: 0\r\nCache-Control: no-store\r\n\r\n";
        co.write(cab.getBytes(StandardCharsets.ISO_8859_1));
        co.flush();
    }

    private static String frase(int e) {
        switch (e) {
            case 200: return "OK";
            case 302: return "Found";
            case 400: return "Bad Request";
            case 403: return "Forbidden";
            case 404: return "Not Found";
            case 405: return "Method Not Allowed";
            case 502: return "Bad Gateway";
            case 503: return "Service Unavailable";
            default: return "Estado";
        }
    }

    // ----------------------------------------------------------------------- utilidades ----
    static String leerLinea(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream(64);
        int c;
        while ((c = in.read()) >= 0) {
            if (c == '\n') {
                byte[] x = b.toByteArray();
                int n = x.length > 0 && x[x.length - 1] == '\r' ? x.length - 1 : x.length;
                return new String(x, 0, n, StandardCharsets.ISO_8859_1);
            }
            b.write(c);
            if (b.size() > MAX_CABECERA) throw new Malo();
        }
        return b.size() == 0 ? null : new String(b.toByteArray(), StandardCharsets.ISO_8859_1);
    }

    private static byte[] leerTodo(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] x = new byte[16384];
        int r;
        while ((r = in.read(x)) >= 0) b.write(x, 0, r);
        return b.toByteArray();
    }

    static void cerrar(Closeable c) {
        if (c == null) return;
        try {
            c.close();
        } catch (IOException e) {
            // nada
        }
    }

    static void cerrar(Socket s) {
        if (s == null) return;
        try {
            s.close();
        } catch (IOException e) {
            // nada
        }
    }

    static void cerrar(ServerSocket s) {
        if (s == null) return;
        try {
            s.close();
        } catch (IOException e) {
            // nada
        }
    }

    /** Petición o respuesta mal formada. */
    static final class Malo extends IOException {
        private static final long serialVersionUID = 1L;

        Malo() {
            super("mal formado");
        }
    }

    /** Primera línea + cabeceras de un mensaje HTTP/1.1. */
    static final class Mensaje {
        String primera;
        final ArrayList<String[]> campos = new ArrayList<>();

        /** null si la conexión se cerró limpia antes de empezar. */
        static Mensaje leer(InputStream in) throws IOException {
            String l = leerLinea(in);
            while (l != null && l.isEmpty()) l = leerLinea(in);     // líneas vacías sueltas entre mensajes
            if (l == null) return null;
            Mensaje m = new Mensaje();
            m.primera = l;
            int total = l.length();
            while (true) {
                String c = leerLinea(in);
                if (c == null) throw new IOException("cortado a mitad");
                if (c.isEmpty()) break;
                total += c.length();
                if (total > MAX_CABECERA || m.campos.size() > 200) throw new Malo();
                if ((c.charAt(0) == ' ' || c.charAt(0) == '\t') && !m.campos.isEmpty()) {     // línea doblada (antigua)
                    String[] ult = m.campos.get(m.campos.size() - 1);
                    ult[1] = ult[1] + " " + c.trim();
                    continue;
                }
                int dos = c.indexOf(':');
                if (dos <= 0) throw new Malo();
                m.campos.add(new String[]{c.substring(0, dos).trim(), c.substring(dos + 1).trim()});
            }
            return m;
        }

        String valor(String nombre) {
            for (String[] c : campos) if (c[0].equalsIgnoreCase(nombre)) return c[1];
            return null;
        }

        void poner(String nombre, String valor) {
            boolean puesto = false;
            for (int i = 0; i < campos.size(); i++) {
                if (campos.get(i)[0].equalsIgnoreCase(nombre)) {
                    if (!puesto) {
                        campos.set(i, new String[]{nombre, valor});
                        puesto = true;
                    } else {
                        campos.remove(i--);
                    }
                }
            }
            if (!puesto) campos.add(new String[]{nombre, valor});
        }

        void quitar(String nombre) {
            campos.removeIf(c -> c[0].equalsIgnoreCase(nombre));
        }

        /** Quita nuestra galleta de «Cookie» (el PC no tiene por qué verla). */
        void quitarGalleta(String nombre) {
            for (int i = 0; i < campos.size(); i++) {
                String[] c = campos.get(i);
                if (!c[0].equalsIgnoreCase("Cookie")) continue;
                StringBuilder resto = new StringBuilder();
                for (String parte : c[1].split(";")) {
                    String p = parte.trim();
                    if (p.isEmpty() || p.startsWith(nombre + "=")) continue;
                    if (resto.length() > 0) resto.append("; ");
                    resto.append(p);
                }
                if (resto.length() == 0) campos.remove(i--);
                else c[1] = resto.toString();
            }
        }

        int estado() {
            String[] p = primera.split(" ", 3);
            try {
                return p.length >= 2 ? Integer.parseInt(p[1]) : -1;
            } catch (NumberFormatException e) {
                return -1;
            }
        }

        boolean trozos() {
            String te = valor("Transfer-Encoding");
            return te != null && te.toLowerCase(Locale.ROOT).contains("chunked");
        }

        long largo() {
            String l = valor("Content-Length");
            if (l == null) return -1;
            try {
                long n = Long.parseLong(l.trim());
                return n >= 0 ? n : -1;
            } catch (NumberFormatException e) {
                return -1;
            }
        }

        /** ¿Hay que cerrar la conexión después de este mensaje? */
        boolean cerrar() {
            String c = valor("Connection");
            boolean http10 = primera.startsWith("HTTP/1.0") || primera.endsWith("HTTP/1.0");
            if (c == null) return http10;
            String v = c.toLowerCase(Locale.ROOT);
            if (v.contains("close")) return true;
            return http10 && !v.contains("keep-alive");
        }

        byte[] bytes() {
            StringBuilder b = new StringBuilder(primera).append("\r\n");
            for (String[] c : campos) b.append(c[0]).append(": ").append(c[1]).append("\r\n");
            return b.append("\r\n").toString().getBytes(StandardCharsets.ISO_8859_1);
        }
    }
}
