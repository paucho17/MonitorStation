"""Pruebas de los endpoints BI (Power BI) y del modulo de reportes."""

import io

import pytest
from openpyxl import load_workbook

CLAVE_BI = {"X-BI-Key": "clave-bi-de-prueba"}


@pytest.mark.parametrize("ruta", ["mediciones", "alertas", "riego", "umbrales"])
def test_bi_exige_clave(cliente, ruta):
    assert cliente.get(f"/api/bi/{ruta}").status_code == 401
    assert cliente.get(f"/api/bi/{ruta}", headers={"X-BI-Key": "incorrecta"}).status_code == 401


def test_bi_no_acepta_jwt_de_usuario(cliente, admin):
    assert cliente.get("/api/bi/mediciones", headers=admin).status_code == 401


@pytest.mark.parametrize("ruta", ["mediciones", "alertas", "riego", "umbrales"])
def test_bi_json_y_csv(cliente, ruta):
    r = cliente.get(f"/api/bi/{ruta}", headers=CLAVE_BI)
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    c = cliente.get(f"/api/bi/{ruta}?formato=csv", headers=CLAVE_BI)
    assert c.status_code == 200 and c.headers["content-type"].startswith("text/csv")


def test_bi_sin_datos_personales_ni_ids(cliente):
    filas = cliente.get("/api/bi/mediciones", headers=CLAVE_BI).json()
    if filas:
        prohibidas = {"id", "usuario", "email", "password_hash", "api_key_hash"}
        assert not prohibidas & set(filas[0].keys())
        assert {"hora", "ambito", "variable", "promedio"} <= set(filas[0].keys())


def test_reporte_pdf_y_xlsx(cliente, admin):
    for tipo in ("resumen", "alertas"):
        pdf = cliente.get(f"/api/reportes/{tipo}.pdf", headers=admin)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        xls = cliente.get(f"/api/reportes/{tipo}.xlsx?ambito=MANGLAR", headers=admin)
        assert xls.status_code == 200
        libro = load_workbook(io.BytesIO(xls.content))
        assert libro.active["A1"].value.startswith("IoT-Mangrove")


def test_reporte_filtros_y_validaciones(cliente, admin):
    ok = cliente.get("/api/reportes/alertas.xlsx?nivel=CRITICO&variable=ph&nodo=0xaa", headers=admin)
    assert ok.status_code == 200
    assert cliente.get("/api/reportes/inexistente.pdf", headers=admin).status_code == 404
    assert cliente.get("/api/reportes/resumen.doc", headers=admin).status_code == 422


def test_reporte_requiere_sesion(cliente):
    assert cliente.get("/api/reportes/resumen.pdf").status_code == 401


def test_envio_sin_smtp_responde_503(cliente, admin, monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    r = cliente.post("/api/reportes/enviar", headers=admin, json={"destino": "a@b.co"})
    assert r.status_code == 503


def test_envio_valida_destino(cliente, admin):
    r = cliente.post("/api/reportes/enviar", headers=admin, json={"destino": "no-es-correo"})
    assert r.status_code == 422


def test_tablero_requiere_sesion_y_valida_https(cliente, admin, monkeypatch):
    assert cliente.get("/api/tablero").status_code == 401
    monkeypatch.delenv("POWERBI_EMBED_URL", raising=False)
    assert cliente.get("/api/tablero", headers=admin).json() == {"url": None}
    monkeypatch.setenv("POWERBI_EMBED_URL", "https://app.powerbi.com/view?r=prueba")
    assert cliente.get("/api/tablero", headers=admin).json()["url"].startswith("https://")
    monkeypatch.setenv("POWERBI_EMBED_URL", "http://inseguro.example")
    assert cliente.get("/api/tablero", headers=admin).json() == {"url": None}
