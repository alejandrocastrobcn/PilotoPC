package com.pilotopc.movil;

import android.Manifest;
import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.LinearInterpolator;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.google.zxing.BarcodeFormat;
import com.journeyapps.barcodescanner.BarcodeView;
import com.journeyapps.barcodescanner.CameraPreview;
import com.journeyapps.barcodescanner.DefaultDecoderFactory;
import com.journeyapps.barcodescanner.Size;

import java.util.Collections;

/**
 * Lector de QR a pantalla completa con el diseño de la app. Devuelve el texto en el extra «texto».
 * Extras de entrada: «titulo» y «pista» (qué hay que enfocar).
 */
public class EscanerActivity extends Activity {
    static final String TEXTO = "texto";
    private static final int PERMISO_CAMARA = 41;

    private BarcodeView camara;
    private Marco marco;
    private TextView aviso;
    private TextView linterna;
    private boolean luz;
    private boolean leido;

    @Override
    protected void onCreate(Bundle guardado) {
        super.onCreate(guardado);
        FrameLayout raiz = new FrameLayout(this);
        raiz.setBackgroundColor(Color.BLACK);

        camara = new BarcodeView(this);
        camara.setDecoderFactory(new DefaultDecoderFactory(Collections.singletonList(BarcodeFormat.QR_CODE)));
        int lado = (int) (Math.min(getResources().getDisplayMetrics().widthPixels, getResources().getDisplayMetrics().heightPixels) * 0.68f);
        camara.setFramingRectSize(new Size(lado, lado));
        camara.getCameraSettings().setAutoFocusEnabled(true);
        camara.getCameraSettings().setContinuousFocusEnabled(true);
        raiz.addView(camara, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        marco = new Marco(this);
        raiz.addView(marco, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        camara.addStateListener(new CameraPreview.StateListener() {
            @Override
            public void previewSized() {
                marco.poner(camara.getFramingRect());
            }

            @Override
            public void previewStarted() {
            }

            @Override
            public void previewStopped() {
            }

            @Override
            public void cameraError(Exception error) {
                mostrarAviso("No puedo abrir la cámara. Ciérrala en otras apps y vuelve a probar.", false);
            }

            @Override
            public void cameraClosed() {
            }
        });

        // Arriba: cerrar y título
        LinearLayout arriba = new LinearLayout(this);
        arriba.setOrientation(LinearLayout.VERTICAL);
        arriba.setPadding(dp(20), dp(44), dp(20), 0);
        TextView cerrar = boton("✕  Cerrar");
        cerrar.setOnClickListener(v -> cancelar());
        LinearLayout.LayoutParams lpCerrar = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        arriba.addView(cerrar, lpCerrar);
        TextView titulo = texto(textoExtra("titulo", "Escanea el código de tu PC"), 22, Color.WHITE, true);
        titulo.setPadding(0, dp(22), 0, dp(6));
        arriba.addView(titulo);
        String pista = textoExtra("pista", "");
        if (!pista.isEmpty()) arriba.addView(texto(pista, 15, Color.parseColor("#B8BECC"), false));
        raiz.addView(arriba, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP));

        // Abajo: linterna y avisos
        LinearLayout abajo = new LinearLayout(this);
        abajo.setOrientation(LinearLayout.VERTICAL);
        abajo.setGravity(Gravity.CENTER_HORIZONTAL);
        abajo.setPadding(dp(24), 0, dp(24), dp(48));
        aviso = texto("", 15, Color.WHITE, false);
        aviso.setGravity(Gravity.CENTER);
        aviso.setVisibility(View.GONE);
        aviso.setPadding(0, 0, 0, dp(16));
        abajo.addView(aviso);
        linterna = boton("Linterna");
        linterna.setOnClickListener(v -> alternarLuz());
        if (getPackageManager().hasSystemFeature(PackageManager.FEATURE_CAMERA_FLASH)) abajo.addView(linterna);
        raiz.addView(abajo, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM));

        setContentView(raiz);
        if (!tienePermiso()) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, PERMISO_CAMARA);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (tienePermiso()) empezar();
    }

    @Override
    protected void onPause() {
        camara.pause();
        super.onPause();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        cancelar();
    }

    @Override
    public void onRequestPermissionsResult(int peticion, String[] permisos, int[] resultados) {
        super.onRequestPermissionsResult(peticion, permisos, resultados);
        if (peticion != PERMISO_CAMARA) return;
        if (resultados.length > 0 && resultados[0] == PackageManager.PERMISSION_GRANTED) {
            empezar();
        } else {
            mostrarAviso("PilotoPC necesita la cámara para leer el código. Pulsa aquí para permitirla en los ajustes.", true);
        }
    }

    private boolean tienePermiso() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    private void empezar() {
        aviso.setVisibility(View.GONE);
        camara.resume();
        camara.decodeSingle(r -> {
            if (leido || r == null || r.getText() == null) return;
            leido = true;
            vibrar();
            setResult(RESULT_OK, new Intent().putExtra(TEXTO, r.getText()));
            finish();
        });
    }

    private void cancelar() {
        setResult(RESULT_CANCELED);
        finish();
    }

    private void alternarLuz() {
        luz = !luz;
        camara.setTorch(luz);
        linterna.setText(luz ? "Apagar la linterna" : "Linterna");
    }

    private void mostrarAviso(String t, boolean abreAjustes) {
        runOnUiThread(() -> {
            aviso.setText(t);
            aviso.setVisibility(View.VISIBLE);
            aviso.setOnClickListener(abreAjustes ? v -> {
                try {
                    startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
                } catch (RuntimeException e) {
                    // sin pantalla de ajustes: nada
                }
            } : null);
        });
    }

    @SuppressWarnings("deprecation")
    private void vibrar() {
        Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
        if (v == null || !v.hasVibrator()) return;
        try {
            if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(30, VibrationEffect.DEFAULT_AMPLITUDE));
            else v.vibrate(30);
        } catch (SecurityException e) {
            // sin permiso de vibrar: no pasa nada
        }
    }

    private String textoExtra(String clave, String porDefecto) {
        String t = getIntent().getStringExtra(clave);
        return t == null ? porDefecto : t;
    }

    private TextView texto(String t, int sp, int color, boolean negrita) {
        TextView v = new TextView(this);
        v.setText(t);
        v.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        v.setTextColor(color);
        v.setShadowLayer(dp(6), 0, 0, Color.argb(160, 0, 0, 0));
        if (negrita) v.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return v;
    }

    private TextView boton(String t) {
        TextView b = texto(t, 15, Color.WHITE, true);
        b.setShadowLayer(0, 0, 0, 0);
        b.setPadding(dp(16), dp(10), dp(16), dp(10));
        GradientDrawable fondo = new GradientDrawable();
        fondo.setCornerRadius(dp(999));
        fondo.setColor(Color.argb(150, 19, 22, 30));
        fondo.setStroke(dp(1), Color.argb(40, 255, 255, 255));
        b.setBackground(fondo);
        b.setClickable(true);
        b.setFocusable(true);
        return b;
    }

    private int dp(float v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    /** El velo oscuro con la ventana del QR, sus esquinas con degradado y una línea que barre. */
    private static final class Marco extends View {
        private final Paint velo = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint esquinas = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint linea = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path agujero = new Path();
        private final Path bordes = new Path();
        private final RectF caja = new RectF();
        private final ValueAnimator barrer = ValueAnimator.ofFloat(0f, 1f);
        private float barrido;
        private final float d;

        Marco(Context c) {
            super(c);
            d = c.getResources().getDisplayMetrics().density;
            velo.setColor(Color.argb(170, 5, 7, 11));
            esquinas.setStyle(Paint.Style.STROKE);
            esquinas.setStrokeWidth(4 * d);
            esquinas.setStrokeCap(Paint.Cap.ROUND);
            linea.setStrokeWidth(2 * d);
            barrer.setDuration(2200);
            barrer.setRepeatMode(ValueAnimator.REVERSE);
            barrer.setRepeatCount(ValueAnimator.INFINITE);
            barrer.setInterpolator(new LinearInterpolator());
            barrer.addUpdateListener(x -> {
                barrido = (float) x.getAnimatedValue();
                invalidate();
            });
        }

        @Override
        protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            barrer.start();
        }

        @Override
        protected void onDetachedFromWindow() {
            barrer.cancel();
            super.onDetachedFromWindow();
        }

        @Override
        protected void onSizeChanged(int w, int h, int ow, int oh) {
            super.onSizeChanged(w, h, ow, oh);
            if (caja.isEmpty()) {
                float l = Math.min(w, h) * 0.68f;
                poner(new Rect((int) ((w - l) / 2), (int) ((h - l) / 2), (int) ((w + l) / 2), (int) ((h + l) / 2)));
            } else {
                rehacer();
            }
        }

        void poner(Rect r) {
            if (r == null || r.isEmpty()) return;
            caja.set(r);
            rehacer();
            invalidate();
        }

        private void rehacer() {
            float r = 22 * d;
            agujero.reset();
            agujero.setFillType(Path.FillType.EVEN_ODD);
            agujero.addRect(0, 0, getWidth(), getHeight(), Path.Direction.CW);
            agujero.addRoundRect(caja, r, r, Path.Direction.CW);
            float largo = 34 * d;
            float l = caja.left, t = caja.top, rr = caja.right, b = caja.bottom;
            bordes.reset();
            bordes.moveTo(l, t + largo);
            bordes.lineTo(l, t + r);
            bordes.quadTo(l, t, l + r, t);
            bordes.lineTo(l + largo, t);
            bordes.moveTo(rr - largo, t);
            bordes.lineTo(rr - r, t);
            bordes.quadTo(rr, t, rr, t + r);
            bordes.lineTo(rr, t + largo);
            bordes.moveTo(rr, b - largo);
            bordes.lineTo(rr, b - r);
            bordes.quadTo(rr, b, rr - r, b);
            bordes.lineTo(rr - largo, b);
            bordes.moveTo(l + largo, b);
            bordes.lineTo(l + r, b);
            bordes.quadTo(l, b, l, b - r);
            bordes.lineTo(l, b - largo);
            esquinas.setShader(new LinearGradient(l, t, rr, b, Color.parseColor("#22D3EE"), Color.parseColor("#8B5CF6"),
                    Shader.TileMode.CLAMP));
            linea.setShader(new LinearGradient(l, 0, rr, 0, new int[]{Color.TRANSPARENT, Color.parseColor("#B322D3EE"),
                    Color.TRANSPARENT}, null, Shader.TileMode.CLAMP));
        }

        @Override
        protected void onDraw(Canvas c) {
            if (caja.isEmpty()) return;
            c.drawPath(agujero, velo);
            c.drawPath(bordes, esquinas);
            float y = caja.top + 14 * d + (caja.height() - 28 * d) * barrido;
            c.save();
            c.translate(0, y);
            c.drawLine(caja.left + 18 * d, 0, caja.right - 18 * d, 0, linea);
            c.restore();
        }
    }
}
