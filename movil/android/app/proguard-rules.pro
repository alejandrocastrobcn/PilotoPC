# Lo que llaman las páginas desde JavaScript (window.PilotoApp)
-keepclassmembers class com.pilotopc.movil.MainActivity$PuenteWeb {
    @android.webkit.JavascriptInterface <methods>;
}

# zxing-android-embedded trae ScanContract (AndroidX) que no se usa: sin AndroidX no hace falta avisar
-dontwarn androidx.**
