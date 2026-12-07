/**
 * Configuracion de red del cliente.
 *
 * En el navegador las rutas son relativas (/api, /aux): las atiende el mismo
 * servidor que sirve el panel (Nginx en produccion, el proxy de Vite en
 * desarrollo). En la aplicacion movil (Capacitor) la pagina se sirve desde
 * https://localhost dentro del dispositivo, asi que las peticiones deben ir a
 * una URL absoluta. Se define al compilar con VITE_API_BASE, por ejemplo:
 *
 *   VITE_API_BASE=https://iotmangrove.info npm run build
 *
 * Sin la variable, el comportamiento es el de siempre (rutas relativas).
 */
const base = import.meta.env.VITE_API_BASE ?? '';

/** Origen del servidor sin barra final; cadena vacia en el navegador. */
export const BASE_URL = base.replace(/\/+$/, '');
