package com.pilotopc.movil.nucleo;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.Locale;
import java.util.concurrent.ThreadLocalRandom;

import javax.net.ssl.SNIHostName;
import javax.net.ssl.SSLParameters;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

/**
 * Un WebSocket (RFC 6455) hacia el PC, en Java puro: lo usa «Manejar el móvil desde el PC» para mandar la pantalla
 * y recibir los toques aunque la app esté cerrada (el servicio no tiene WebView ni pasarela).
 *
 * <p>Habla ws:// por la WiFi y wss:// por el túnel (comprobando el certificado y el nombre). Contesta solo a los
 * «ping» del PC; si el PC deja de dar señales {@link #msSilencio} ms, la conexión se da por muerta.
 */
public final class CanalWs implements Closeable {

    public interface Oyente {
        void texto(String texto);

        void binario(byte[] datos);
    }

    /** Las pruebas cambian esto para fiarse del túnel de imitación. */
    public static volatile SSLSocketFactory tls;

    private static final String GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
    private static final int MAX_MENSAJE = 4 * 1024 * 1024;

    private final Socket s;
    private final InputStream in;
    private final OutputStream out;
    private final Object cerrojo = new Object();
    private final byte[] trozo = new byte[16384];
    private volatile boolean cerrado;
    /** Código con que cerró el PC (4401, 4403…) o -1 si se cortó sin más. */
    public volatile int codigoCierre = -1;
    public volatile String motivoCierre = "";
    private volatile long ultimoDato = System.currentTimeMillis();
    private volatile long bytesEnviados;

    /** Lo que tarda el PC en dar señales antes de dar la conexión por muerta (el PC manda «ping» cada 20 s). */
    public static int msSilencio = 60000;

    private CanalWs(Socket s, InputStream in, OutputStream out) {
        this.s = s;
        this.in = in;
        this.out = out;
    }

    /**
     * Conecta con {@code base} («http://192.168.1.20:8765» o «https://x.trycloudflare.com») y abre {@code ruta}.
     */
    public static CanalWs abrir(String base, String ruta, int msConectar) throws IOException {
        URI u;
        try {
            u = new URI(base.trim());
        } catch (Exception e) {
            throw new IOException("Dirección no válida: " + base);
        }
        String esquema = u.getScheme() == null ? "" : u.getScheme().toLowerCase(Locale.ROOT);
        boolean seguro = esquema.equals("https") || esquema.equals("wss");
        if (!seguro && !esquema.equals("http") && !esquema.equals("ws")) throw new IOException("Dirección no válida: " + base);
        String host = u.getHost();
        if (host == null || host.isEmpty()) throw new IOException("Dirección no válida: " + base);
        int puerto = u.getPort() > 0 ? u.getPort() : seguro ? 443 : 80;
        Socket s = new Socket();
        try {
            s.setTcpNoDelay(true);
            s.connect(new InetSocketAddress(host, puerto), msConectar);
            s.setSoTimeout(msConectar);
            Socket final_ = s;
            if (seguro) {
                SSLSocketFactory f = tls != null ? tls : (SSLSocketFactory) SSLSocketFactory.getDefault();
                SSLSocket t = (SSLSocket) f.createSocket(s, host, puerto, true);
                SSLParameters p = t.getSSLParameters();
                p.setEndpointIdentificationAlgorithm("HTTPS");
                if (!host.matches("[0-9.]+") && !host.contains(":")) {
                    p.setServerNames(Collections.singletonList(new SNIHostName(host)));
                }
                t.setSSLParameters(p);
                t.startHandshake();
                final_ = t;
            }
            InputStream in = new BufferedInputStream(final_.getInputStream(), 65536);
            OutputStream out = new BufferedOutputStream(final_.getOutputStream(), 65536);
            byte[] k = new byte[16];
            new SecureRandom().nextBytes(k);
            String llave = base64(k);
            boolean puertoNormal = puerto == (seguro ? 443 : 80);
            String peticion = "GET " + ruta + " HTTP/1.1\r\n"
                    + "Host: " + (host.contains(":") ? "[" + host + "]" : host) + (puertoNormal ? "" : ":" + puerto) + "\r\n"
                    + "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                    + "Sec-WebSocket-Key: " + llave + "\r\nSec-WebSocket-Version: 13\r\n"
                    + "User-Agent: PilotoPC-Android\r\nCache-Control: no-cache\r\n\r\n";
            out.write(peticion.getBytes(StandardCharsets.US_ASCII));
            out.flush();
            String cabeceras = leerCabeceras(in);
            String primera = cabeceras.split("\r\n", 2)[0];
            if (!primera.matches("HTTP/1\\.[01] 101.*")) throw new IOException("El PC no abrió el canal: " + primera);
            String esperada = base64(sha1(llave + GUID));
            boolean ok = false;
            for (String l : cabeceras.split("\r\n")) {
                int i = l.indexOf(':');
                if (i > 0 && l.substring(0, i).trim().equalsIgnoreCase("Sec-WebSocket-Accept")
                        && l.substring(i + 1).trim().equals(esperada)) ok = true;
            }
            if (!ok) throw new IOException("Respuesta del PC no válida");
            final_.setSoTimeout(msSilencio);
            return new CanalWs(final_, in, out);
        } catch (IOException | RuntimeException e) {
            try {
                s.close();
            } catch (IOException ignorada) {
                // nada
            }
            throw e instanceof IOException ? (IOException) e : new IOException(e.getMessage(), e);
        }
    }

    private static String leerCabeceras(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        int estado = 0;
        while (estado < 4) {
            int c = in.read();
            if (c < 0) throw new EOFException("El PC cerró la conexión");
            b.write(c);
            if (b.size() > 16384) throw new IOException("Cabeceras demasiado largas");
            if ((estado == 0 || estado == 2) && c == '\r') estado++;
            else if ((estado == 1 || estado == 3) && c == '\n') estado++;
            else estado = c == '\r' ? 1 : 0;
        }
        return b.toString("ISO-8859-1");
    }

    /** base64 normal, con «=» (el que pide el saludo de WebSocket). */
    static String base64(byte[] b) {
        StringBuilder s = new StringBuilder(B64.codificar(b).replace('-', '+').replace('_', '/'));
        while (s.length() % 4 != 0) s.append('=');
        return s.toString();
    }

    private static byte[] sha1(String s) {
        try {
            return MessageDigest.getInstance("SHA-1").digest(s.getBytes(StandardCharsets.US_ASCII));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    // ------------------------------------------------------------------------- enviar ----
    public void texto(String t) throws IOException {
        byte[] b = t.getBytes(StandardCharsets.UTF_8);
        trama(0x1, b, 0, b.length, null);
    }

    /** Un mensaje binario: {@code cabecera} + {@code datos[desde..desde+n]} (sin copiarlos antes). */
    public void binario(byte[] cabecera, byte[] datos, int desde, int n) throws IOException {
        trama(0x2, datos, desde, n, cabecera);
    }

    private void trama(int op, byte[] datos, int desde, int n, byte[] cabecera) throws IOException {
        if (cerrado) throw new IOException("Canal cerrado");
        int extra = cabecera == null ? 0 : cabecera.length;
        long largo = (long) n + extra;
        int m = ThreadLocalRandom.current().nextInt();
        byte[] mascara = {(byte) (m >>> 24), (byte) (m >>> 16), (byte) (m >>> 8), (byte) m};
        synchronized (cerrojo) {
            out.write(0x80 | op);
            if (largo < 126) {
                out.write(0x80 | (int) largo);
            } else if (largo < 65536) {
                out.write(0x80 | 126);
                out.write((int) (largo >>> 8));
                out.write((int) largo);
            } else {
                out.write(0x80 | 127);
                for (int i = 7; i >= 0; i--) out.write((int) (largo >>> (8 * i)));
            }
            out.write(mascara);
            int pos = 0;
            if (cabecera != null) pos = enmascarar(cabecera, 0, cabecera.length, mascara, pos);
            enmascarar(datos, desde, n, mascara, pos);
            out.flush();
            bytesEnviados += largo;
        }
    }

    private int enmascarar(byte[] b, int desde, int n, byte[] mascara, int pos) throws IOException {
        int hecho = 0;
        while (hecho < n) {
            int k = Math.min(trozo.length, n - hecho);
            for (int i = 0; i < k; i++) trozo[i] = (byte) (b[desde + hecho + i] ^ mascara[(pos + i) & 3]);
            out.write(trozo, 0, k);
            hecho += k;
            pos += k;
        }
        return pos;
    }

    public long bytesEnviados() {
        return bytesEnviados;
    }

    // ------------------------------------------------------------------------- recibir ----
    /** Lee hasta que se cierre (bloquea). Devuelve normalmente si el PC cerró; lanza si se cortó. */
    public void leer(Oyente o) throws IOException {
        ByteArrayOutputStream partes = null;
        int opPartes = 0;
        while (!cerrado) {
            int b0 = leerByte();
            int b1 = leerByte();
            boolean fin = (b0 & 0x80) != 0;
            int op = b0 & 0x0F;
            boolean conMascara = (b1 & 0x80) != 0;
            long largo = b1 & 0x7F;
            if (largo == 126) largo = (leerByte() << 8) | leerByte();
            else if (largo == 127) {
                largo = 0;
                for (int i = 0; i < 8; i++) largo = (largo << 8) | leerByte();
            }
            if (largo > MAX_MENSAJE || largo < 0) throw new IOException("Mensaje demasiado grande");
            byte[] mascara = null;
            if (conMascara) {
                mascara = new byte[4];
                leerTodo(mascara, 4);
            }
            byte[] datos = new byte[(int) largo];
            leerTodo(datos, datos.length);
            if (mascara != null) for (int i = 0; i < datos.length; i++) datos[i] ^= mascara[i & 3];
            ultimoDato = System.currentTimeMillis();
            if (op == 0x9) {                                   // ping → pong
                synchronized (cerrojo) {
                    if (!cerrado) tramaControl(0xA, datos);
                }
                continue;
            }
            if (op == 0xA) continue;
            if (op == 0x8) {
                if (datos.length >= 2) {
                    codigoCierre = ((datos[0] & 0xFF) << 8) | (datos[1] & 0xFF);
                    motivoCierre = new String(datos, 2, datos.length - 2, StandardCharsets.UTF_8);
                } else {
                    codigoCierre = 1005;
                }
                synchronized (cerrojo) {
                    try {
                        if (!cerrado) tramaControl(0x8, datos.length >= 2 ? new byte[]{datos[0], datos[1]} : new byte[0]);
                    } catch (IOException ignorada) {
                        // da igual: se cierra
                    }
                }
                close();
                return;
            }
            if (op == 0x0) {
                if (partes == null) throw new IOException("Trozo sin principio");
                partes.write(datos);
                if (partes.size() > MAX_MENSAJE) throw new IOException("Mensaje demasiado grande");
                if (!fin) continue;
                datos = partes.toByteArray();
                op = opPartes;
                partes = null;
            } else if (!fin) {
                partes = new ByteArrayOutputStream();
                partes.write(datos);
                opPartes = op;
                continue;
            }
            if (op == 0x1) o.texto(new String(datos, StandardCharsets.UTF_8));
            else if (op == 0x2) o.binario(datos);
        }
    }

    private void tramaControl(int op, byte[] datos) throws IOException {
        int m = ThreadLocalRandom.current().nextInt();
        byte[] mascara = {(byte) (m >>> 24), (byte) (m >>> 16), (byte) (m >>> 8), (byte) m};
        out.write(0x80 | op);
        out.write(0x80 | datos.length);
        out.write(mascara);
        for (int i = 0; i < datos.length; i++) out.write(datos[i] ^ mascara[i & 3]);
        out.flush();
    }

    private int leerByte() throws IOException {
        int c = in.read();
        if (c < 0) throw new EOFException("El PC cortó la conexión");
        return c;
    }

    private void leerTodo(byte[] b, int n) throws IOException {
        int hecho = 0;
        while (hecho < n) {
            int k = in.read(b, hecho, n - hecho);
            if (k < 0) throw new EOFException("El PC cortó la conexión");
            hecho += k;
        }
    }

    public long msDesdeUltimoDato() {
        return System.currentTimeMillis() - ultimoDato;
    }

    public boolean cerrado() {
        return cerrado;
    }

    /** Cierre ordenado (avisa al PC) y luego corta. */
    public void cerrar(int codigo) {
        if (cerrado) return;
        synchronized (cerrojo) {
            try {
                tramaControl(0x8, new byte[]{(byte) (codigo >>> 8), (byte) codigo});
            } catch (IOException ignorada) {
                // da igual
            }
        }
        close();
    }

    @Override
    public void close() {
        cerrado = true;
        try {
            s.close();
        } catch (IOException ignorada) {
            // nada
        }
    }
}
