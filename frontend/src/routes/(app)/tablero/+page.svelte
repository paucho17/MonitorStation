<script>
	import { onMount } from 'svelte';
	import { solicitar } from '#lib/servicios/cliente.js';
	import { Card, Alert, Spinner } from '#lib';

	/** @type {string|null|undefined} undefined mientras carga */
	let url = $state(undefined);
	let error = $state('');

	onMount(async () => {
		try {
			url = (await solicitar('/api/tablero')).url;
		} catch (e) {
			error = e.message ?? String(e);
			url = null;
		}
	});
</script>

<svelte:head><title>Tablero | IoT-Mangrove</title></svelte:head>

<div class="pagina">
	<h1>Tablero Power BI</h1>
	<p class="muted">Indicadores del monitoreo construidos en Power BI a partir de los datos agregados de la plataforma.</p>

	{#if error}<Alert tone="danger">{error}</Alert>{/if}

	{#if url === undefined}
		<Spinner />
	{:else if url}
		<iframe title="Tablero de Power BI" src={url} allowfullscreen></iframe>
		<p class="muted"><a href={url} target="_blank" rel="noopener noreferrer">Abrir el tablero en una pestana nueva</a></p>
	{:else}
		<Card title="Tablero sin publicar">
			<p>Todavia no hay un informe de Power BI configurado. Para activarlo:</p>
			<ol>
				<li>Abra el informe en Power BI Desktop y publiquelo en el servicio de Power BI.</li>
				<li>En el servicio, use Archivo, Insertar informe, Publicar en la web y copie la URL del enlace.</li>
				<li>Defina esa URL en la variable <code>POWERBI_EMBED_URL</code> del servidor y recree la API.</li>
			</ol>
			<p class="muted">Publicar en la web hace publico el informe: use solo datos agregados, sin informacion personal.</p>
		</Card>
	{/if}
</div>

<style>
	.pagina {
		display: flex;
		flex-direction: column;
		gap: 1rem;
	}
	iframe {
		width: 100%;
		min-height: 75vh;
		border: 1px solid var(--color-border);
		border-radius: var(--radius);
		background: var(--color-surface);
	}
</style>
