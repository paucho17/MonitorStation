<script>
	import { descargarBlob, solicitar } from '#lib/servicios/cliente.js';
	import { guardarArchivo } from '#lib/servicios/descarga.js';
	import { sesion } from '#lib/estado/sesion.svelte.js';
	import { Card, Input, Select, Button, Alert } from '#lib';

	let tipo = $state('resumen');
	let formato = $state('pdf');
	let filtros = $state({ ambito: '', nodo: '', variable: '', nivel: '', desde: '', hasta: '' });
	let destino = $state('');
	let ocupado = $state(false);
	let error = $state('');
	let aviso = $state('');

	const puedeEnviar = $derived(sesion.puede('reportes', 'crear'));

	/** Filtros activos en el formato que espera la API (sin valores vacios). */
	function criterios() {
		const c = {};
		for (const [k, v] of Object.entries(filtros)) {
			if (!v) continue;
			c[k] = k === 'desde' || k === 'hasta' ? new Date(v).toISOString() : v.trim();
		}
		// El nivel solo existe en el reporte de alertas
		if (tipo !== 'alertas') delete c.nivel;
		return c;
	}

	async function descargar() {
		ocupado = true;
		error = aviso = '';
		try {
			const blob = await descargarBlob(`/api/reportes/${tipo}.${formato}`, criterios());
			const marca = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
			await guardarArchivo(blob, `reporte_${tipo}_${marca}.${formato}`);
			aviso = 'Reporte generado';
		} catch (e) {
			error = e.message ?? String(e);
		} finally {
			ocupado = false;
		}
	}

	async function enviar() {
		ocupado = true;
		error = aviso = '';
		try {
			const cuerpo = { ...criterios(), tipo, formato };
			if (destino.trim()) cuerpo.destino = destino.trim();
			const r = await solicitar('/api/reportes/enviar', { metodo: 'POST', cuerpo });
			aviso = `Reporte enviado a ${r.destino}`;
		} catch (e) {
			error = e.message ?? String(e);
		} finally {
			ocupado = false;
		}
	}
</script>

<svelte:head><title>Reportes | IoT-Mangrove</title></svelte:head>

<div class="pagina">
	<h1>Reportes</h1>
	<p class="muted">Genere un resumen de mediciones o un listado de alertas en PDF o Excel. Los filtros son opcionales.</p>

	{#if aviso}<Alert tone="success" dismissible>{aviso}</Alert>{/if}
	{#if error}<Alert tone="danger" dismissible>{error}</Alert>{/if}

	<Card title="Criterios">
		<form onsubmit={(e) => { e.preventDefault(); descargar(); }}>
			<div class="rejilla">
				<Select label="Reporte" name="tipo" vacio={null} opciones={[{ valor: 'resumen', texto: 'Resumen de mediciones' }, { valor: 'alertas', texto: 'Alertas registradas' }]} bind:value={tipo} />
				<Select label="Formato" name="formato" vacio={null} opciones={[{ valor: 'pdf', texto: 'PDF' }, { valor: 'xlsx', texto: 'Excel (.xlsx)' }]} bind:value={formato} />
				<Select label="Ambito" name="ambito" vacio="Todos" opciones={[{ valor: 'MANGLAR', texto: 'Manglar' }, { valor: 'VIVERO', texto: 'Vivero' }, { valor: 'RIEGO', texto: 'Riego' }]} bind:value={filtros.ambito} />
				<Input label="Nodo (ej. 0XAA)" name="nodo" bind:value={filtros.nodo} />
				<Input label="Variable (ej. ph)" name="variable" bind:value={filtros.variable} />
				{#if tipo === 'alertas'}
					<Select label="Nivel" name="nivel" vacio="Todos" opciones={[{ valor: 'ADVERTENCIA', texto: 'Advertencia' }, { valor: 'CRITICO', texto: 'Critico' }]} bind:value={filtros.nivel} />
				{/if}
				<Input label="Desde" name="desde" type="datetime-local" bind:value={filtros.desde} />
				<Input label="Hasta" name="hasta" type="datetime-local" bind:value={filtros.hasta} />
			</div>
			<div class="fila">
				<Button type="submit" disabled={ocupado}>{ocupado ? 'Generando...' : 'Descargar'}</Button>
			</div>
		</form>
	</Card>

	{#if puedeEnviar}
		<Card title="Enviar por correo">
			<form onsubmit={(e) => { e.preventDefault(); enviar(); }}>
				<Input label="Destino (vacio: el correo de su perfil)" name="destino" type="email" bind:value={destino} />
				<div class="fila">
					<Button type="submit" variant="secondary" disabled={ocupado}>Enviar reporte</Button>
				</div>
				<small class="muted">Se envia con los mismos criterios, tipo y formato de arriba.</small>
			</form>
		</Card>
	{/if}
</div>

<style>
	.pagina {
		display: flex;
		flex-direction: column;
		gap: 1rem;
	}
	form {
		display: flex;
		flex-direction: column;
		gap: 0.9rem;
	}
	.rejilla {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr));
		gap: 0.9rem;
	}
	.fila {
		display: flex;
		gap: 0.6rem;
		flex-wrap: wrap;
	}
</style>
