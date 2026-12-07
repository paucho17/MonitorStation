# Aplicacion movil (Capacitor, Android)

El panel es una aplicacion de una sola pagina (SvelteKit con `adapter-static`), de modo que Capacitor
la empaqueta tal cual dentro de un WebView. El APK no incluye servidor: consume la API por HTTPS.

## Como funciona la conexion

- En el navegador las peticiones van a rutas relativas (`/api`, `/aux`) y las atiende Nginx.
- En el APK la pagina se sirve desde `https://localhost` (origen interno del WebView), por lo que las
  peticiones deben ir a una URL absoluta. Se fija al compilar con `VITE_API_BASE`.
- La API debe aceptar ese origen: agregar `https://localhost` a `CORS_ORIGINS` en el `.env` del servidor
  y reiniciar la API (`docker compose up -d api`).

## Requisitos en el equipo de desarrollo

- Node 22 o superior (`node -v`).
- Android Studio con el SDK de Android instalado (incluye el JDK necesario).
- Para probar en un dispositivo real: depuracion USB activada en el telefono.

## Pasos

```powershell
cd frontend
npm install

# 1. Generar el proyecto Android (solo la primera vez)
npx cap add android

# 2. Compilar el panel apuntando al servidor y copiarlo al proyecto Android
$env:VITE_API_BASE = "https://iotmangrove.info"
npm run movil:sync

# 3. Abrir Android Studio
npm run movil:abrir
```

En Android Studio: esperar la sincronizacion de Gradle y usar `Build > Build Bundle(s) / APK(s) > Build APK(s)`.
El archivo queda en `frontend/android/app/build/outputs/apk/debug/app-debug.apk`. Para instalarlo en el
telefono conectado: `adb install -r app-debug.apk`, o copiar el archivo al dispositivo y abrirlo.

Cada vez que cambie el codigo del panel se repite el paso 2.

## Pendiente

- Almacenar el token en almacenamiento seguro del sistema (hoy usa `sessionStorage`).
- Descarga y apertura de PDF/Excel desde el WebView (plugins Filesystem y Share).
- Comportamiento del iframe de Power BI dentro del WebView.
