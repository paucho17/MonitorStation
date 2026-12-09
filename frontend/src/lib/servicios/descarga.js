/**
 * Entrega de archivos generados en el cliente o descargados de la API.
 *
 * En el navegador se usa un enlace temporal con el atributo download. En la
 * aplicacion movil (Capacitor) ese mecanismo no funciona: el WebView ignora
 * las descargas de blobs. Alli el archivo se escribe en la cache de la app
 * con el plugin Filesystem y se abre la hoja de compartir del sistema
 * (Share), desde la cual el usuario lo guarda en Archivos, Drive, etc.
 */
import { Capacitor } from '@capacitor/core';

/** @param {Blob} blob @returns {Promise<string>} Contenido en base64 sin prefijo */
function aBase64(blob) {
	return new Promise((resolve, reject) => {
		const lector = new FileReader();
		lector.onerror = () => reject(lector.error ?? new Error('No se pudo leer el archivo'));
		lector.onload = () => resolve(String(lector.result).split(',')[1] ?? '');
		lector.readAsDataURL(blob);
	});
}

/**
 * Guarda o comparte un archivo segun la plataforma.
 * @param {Blob|string} contenido Blob o texto (se convierte a Blob)
 * @param {string} nombre Nombre del archivo con extension
 * @param {string} [tipo] Tipo MIME; por defecto el del Blob
 */
export async function guardarArchivo(contenido, nombre, tipo) {
	const blob = contenido instanceof Blob ? contenido : new Blob([contenido], { type: tipo });

	if (!Capacitor.isNativePlatform()) {
		const url = URL.createObjectURL(blob);
		const a = document.createElement('a');
		a.href = url;
		a.download = nombre;
		document.body.appendChild(a);
		a.click();
		a.remove();
		setTimeout(() => URL.revokeObjectURL(url), 10000);
		return;
	}

	const { Filesystem, Directory } = await import('@capacitor/filesystem');
	const { Share } = await import('@capacitor/share');
	const escrito = await Filesystem.writeFile({
		path: nombre,
		data: await aBase64(blob),
		directory: Directory.Cache
	});
	await Share.share({
		title: nombre,
		url: escrito.uri,
		dialogTitle: 'Guardar o compartir archivo'
	});
}
