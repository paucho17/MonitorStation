"""Reportes de monitoreo en PDF y Excel, con envio opcional por correo.

Criterios de filtro: ambito, nodo, variable, nivel de alerta y rango de
fechas. Tablas consultadas: medicion, lectura, nodo, ambito, variable,
unidad_medida, umbral y alerta. Los reportes no muestran identificadores
internos, solo codigos y nombres legibles.
"""

import io
import logging
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.db import get_db
from app.notificaciones import CanalCorreo
from app.security import requerir_permiso

log = logging.getLogger("iotmangrove.reportes")
router = APIRouter(prefix="/api/reportes", tags=["reportes"])

TIPOS = ("resumen", "alertas")
MAX_FILAS = 5000


class Criterios(BaseModel):
    """Filtros comunes de los reportes."""

    ambito: Optional[str] = None
    nodo: Optional[str] = None
    variable: Optional[str] = None
    nivel: Optional[str] = None
    desde: Optional[datetime] = None
    hasta: Optional[datetime] = None


def _condiciones(c: Criterios, campo_fecha: str) -> tuple[str, list]:
    cond, par = [], []
    if c.ambito:
        cond.append("a.codigo = %s")
        par.append(c.ambito.strip().upper())
    if c.nodo:
        cond.append("n.codigo = %s")
        par.append(c.nodo.strip().upper())
    if c.variable:
        cond.append("v.codigo = %s")
        par.append(c.variable.strip().lower())
    if c.nivel:
        cond.append("u.nivel = %s")
        par.append(c.nivel.strip().upper())
    if c.desde:
        cond.append(f"{campo_fecha} >= %s")
        par.append(c.desde)
    if c.hasta:
        cond.append(f"{campo_fecha} < %s")
        par.append(c.hasta)
    return (" AND " + " AND ".join(cond)) if cond else "", par


def _datos(db: psycopg.Connection, tipo: str, c: Criterios) -> tuple[list[str], list[list]]:
    """Devuelve (encabezados, filas) del reporte pedido."""
    if tipo == "resumen":
        # El filtro de nivel solo aplica a alertas: aqui se ignora a proposito
        sin_nivel = c.model_copy(update={"nivel": None})
        filtro, par = _condiciones(sin_nivel, "l.fecha_recepcion")
        filas = db.execute(
            f"""
            SELECT a.nombre AS ambito, n.codigo AS nodo, v.nombre AS variable, um.simbolo AS unidad,
                   count(*) AS muestras, round(min(m.valor)::numeric, 2) AS minimo,
                   round(avg(m.valor)::numeric, 2) AS promedio, round(max(m.valor)::numeric, 2) AS maximo
            FROM medicion m
            JOIN lectura l ON l.id = m.lectura_id
            JOIN nodo n ON n.id = l.nodo_id
            JOIN ambito a ON a.id = n.ambito_id
            JOIN variable v ON v.id = m.variable_id
            JOIN unidad_medida um ON um.id = v.unidad_id
            WHERE m.estado = TRUE AND l.estado = TRUE {filtro}
            GROUP BY a.nombre, n.codigo, v.nombre, um.simbolo
            ORDER BY a.nombre, n.codigo, v.nombre
            LIMIT {MAX_FILAS}
            """,
            par,
        ).fetchall()
        enc = ["Ambito", "Nodo", "Variable", "Unidad", "Muestras", "Minimo", "Promedio", "Maximo"]
    else:
        filtro, par = _condiciones(c, "al.creado")
        filas = db.execute(
            f"""
            SELECT al.creado AS fecha, a.nombre AS ambito, n.codigo AS nodo, v.nombre AS variable,
                   round(m.valor::numeric, 2) AS valor, um.simbolo AS unidad, u.nivel AS nivel,
                   CASE WHEN al.atendida THEN 'Si' ELSE 'No' END AS atendida
            FROM alerta al
            JOIN umbral u ON u.id = al.umbral_id
            JOIN medicion m ON m.id = al.medicion_id
            JOIN variable v ON v.id = m.variable_id
            JOIN unidad_medida um ON um.id = v.unidad_id
            JOIN lectura l ON l.id = m.lectura_id
            JOIN nodo n ON n.id = l.nodo_id
            JOIN ambito a ON a.id = n.ambito_id
            WHERE al.estado = TRUE {filtro}
            ORDER BY al.creado DESC
            LIMIT {MAX_FILAS}
            """,
            par,
        ).fetchall()
        enc = ["Fecha", "Ambito", "Nodo", "Variable", "Valor", "Unidad", "Nivel", "Atendida"]
    return enc, [[_texto(v) for v in fila.values()] for fila in filas]


def _texto(valor) -> str | float | int:
    if isinstance(valor, datetime):
        return valor.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
    if hasattr(valor, "quantize"):  # Decimal
        return float(valor)
    return valor if valor is not None else ""


def _describir(c: Criterios) -> str:
    partes = [f"{k}: {v}" for k, v in c.model_dump(exclude_none=True).items()]
    return "; ".join(partes) if partes else "sin filtros"


def _titulo(tipo: str) -> str:
    return "Resumen de mediciones" if tipo == "resumen" else "Alertas registradas"


def generar_xlsx(tipo: str, c: Criterios, enc: list[str], filas: list[list]) -> bytes:
    libro = Workbook()
    hoja = libro.active
    hoja.title = tipo.capitalize()
    hoja["A1"] = f"IoT-Mangrove - {_titulo(tipo)}"
    hoja["A1"].font = Font(bold=True, size=14)
    hoja["A2"] = f"Criterios: {_describir(c)}"
    hoja["A3"] = f"Generado: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC"
    hoja.append([])
    hoja.append(enc)
    for celda in hoja[5]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F6F54")
        celda.alignment = Alignment(horizontal="center")
    for fila in filas:
        hoja.append(fila)
    for i, titulo in enumerate(enc, start=1):
        ancho = max([len(str(titulo))] + [len(str(f[i - 1])) for f in filas[:200]]) + 2
        hoja.column_dimensions[get_column_letter(i)].width = min(ancho, 40)
    hoja.freeze_panes = "A6"
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def generar_pdf(tipo: str, c: Criterios, enc: list[str], filas: list[list]) -> bytes:
    salida = io.BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=landscape(A4), leftMargin=24, rightMargin=24,
                            topMargin=24, bottomMargin=24, title=_titulo(tipo))
    estilos = getSampleStyleSheet()
    elementos = [
        Paragraph(f"IoT-Mangrove - {_titulo(tipo)}", estilos["Title"]),
        Paragraph(f"Criterios: {_describir(c)}", estilos["Normal"]),
        Paragraph(f"Generado: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC - {len(filas)} filas",
                  estilos["Normal"]),
        Spacer(1, 12),
    ]
    tabla = Table([enc] + (filas or [["Sin datos para los criterios indicados"] + [""] * (len(enc) - 1)]),
                  repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F6F54")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF5F1")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
    ]))
    elementos.append(tabla)
    doc.build(elementos)
    return salida.getvalue()


_FORMATOS = {
    "pdf": (generar_pdf, "application/pdf"),
    "xlsx": (generar_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
}


def _construir(db, tipo: str, formato: str, c: Criterios) -> tuple[bytes, str, str]:
    if tipo not in TIPOS:
        raise HTTPException(404, f"Tipo de reporte desconocido. Disponibles: {', '.join(TIPOS)}")
    if formato not in _FORMATOS:
        raise HTTPException(422, "Formato invalido: use pdf o xlsx")
    enc, filas = _datos(db, tipo, c)
    generar, mime = _FORMATOS[formato]
    return generar(tipo, c, enc, filas), mime, f"reporte_{tipo}_{datetime.now():%Y%m%d_%H%M}.{formato}"


@router.get("/{tipo}.{formato}", summary="Descarga un reporte en PDF o Excel")
def descargar(
    tipo: str,
    formato: str,
    ambito: Optional[str] = Query(None),
    nodo: Optional[str] = Query(None),
    variable: Optional[str] = Query(None),
    nivel: Optional[str] = Query(None, description="ADVERTENCIA o CRITICO (solo reporte de alertas)"),
    desde: Optional[datetime] = Query(None),
    hasta: Optional[datetime] = Query(None),
    _=Depends(requerir_permiso("reportes", "leer")),
    db: psycopg.Connection = Depends(get_db),
):
    criterios = Criterios(ambito=ambito, nodo=nodo, variable=variable, nivel=nivel, desde=desde, hasta=hasta)
    contenido, mime, nombre = _construir(db, tipo, formato, criterios)
    return Response(contenido, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


class SolicitudEnvio(Criterios):
    """Criterios mas el tipo, formato y destino del correo."""

    tipo: str = "resumen"
    formato: str = "pdf"
    destino: Optional[str] = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=150)


@router.post("/enviar", summary="Envia un reporte por correo")
def enviar(
    solicitud: SolicitudEnvio,
    usuario: dict = Depends(requerir_permiso("reportes", "crear")),
    db: psycopg.Connection = Depends(get_db),
):
    """Genera el reporte y lo envia como adjunto. Sin 'destino' usa el
    correo guardado en el perfil del usuario."""
    destino = solicitud.destino or usuario.get("email")
    if not destino:
        raise HTTPException(422, "Indique un destino o guarde un correo en su perfil")

    canal = CanalCorreo()
    if not canal.configurado():
        raise HTTPException(503, "SMTP no configurado en el servidor")

    criterios = Criterios(**solicitud.model_dump(include=set(Criterios.model_fields)))
    contenido, mime, nombre = _construir(db, solicitud.tipo, solicitud.formato, criterios)
    msg = EmailMessage()
    msg["Subject"] = f"IoT-Mangrove: {_titulo(solicitud.tipo)}"
    msg.set_content(f"Se adjunta el reporte solicitado.\nCriterios: {_describir(criterios)}\n")
    tipo_principal, subtipo = mime.split("/", 1)
    msg.add_attachment(contenido, maintype=tipo_principal, subtype=subtipo, filename=nombre)
    try:
        canal.enviar_mensaje(str(destino), msg)
    except Exception as exc:  # noqa: BLE001 - se informa al cliente sin exponer detalles internos
        log.warning("Fallo el envio del reporte: %s", exc)
        raise HTTPException(502, "No se pudo enviar el correo") from exc
    return {"enviado": True, "destino": str(destino), "archivo": nombre}
