"""Endpoints de solo lectura para Power BI (conector Web).

Entregan datos agregados y anonimos: no incluyen identificadores
internos, usuarios, correos ni claves. Se autentican con una clave
dedicada (variable BI_API_KEY) enviada en la cabecera X-BI-Key, de modo
que Power BI nunca recibe credenciales de un usuario del panel.

Cada endpoint acepta ?formato=json (por defecto) o ?formato=csv.
"""

import csv
import hmac
import io
import os
from datetime import datetime
from decimal import Decimal
from typing import Optional

import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse, Response

from app.db import get_db
from app.security import requerir_permiso

router = APIRouter(prefix="/api/bi", tags=["power-bi"])
router_tablero = APIRouter(prefix="/api/tablero", tags=["power-bi"])

# Tope de filas por respuesta, para no saturar el servidor
MAX_FILAS = 50000


def clave_bi(x_bi_key: Optional[str] = Header(default=None)) -> None:
    """Valida la clave de solo lectura de Power BI en tiempo constante."""
    esperada = os.getenv("BI_API_KEY", "")
    if not esperada:
        raise HTTPException(503, "Acceso BI no configurado (falta BI_API_KEY)")
    if not x_bi_key or not hmac.compare_digest(x_bi_key.encode(), esperada.encode()):
        raise HTTPException(401, "Clave BI invalida", headers={"WWW-Authenticate": "X-BI-Key"})


def _respuesta(filas: list[dict], formato: str):
    """Serializa las filas como JSON o CSV (UTF-8 con BOM para Excel)."""
    if formato == "csv":
        salida = io.StringIO()
        if filas:
            escritor = csv.DictWriter(salida, fieldnames=list(filas[0].keys()))
            escritor.writeheader()
            escritor.writerows(filas)
        return Response(
            content="﻿" + salida.getvalue(),
            media_type="text/csv; charset=utf-8",
        )
    return JSONResponse(content=_serializable(filas))


def _serializable(filas: list[dict]) -> list[dict]:
    """Convierte fechas a ISO 8601 y Decimal a float para que el JSON sea valido."""
    def convertir(v):
        if isinstance(v, datetime):
            return v.isoformat()
        if isinstance(v, Decimal):
            return float(v)
        return v

    return [{k: convertir(v) for k, v in fila.items()} for fila in filas]


def _limite(desde: Optional[datetime], hasta: Optional[datetime], campo: str) -> tuple[str, list]:
    cond, par = [], []
    if desde:
        cond.append(f"{campo} >= %s")
        par.append(desde)
    if hasta:
        cond.append(f"{campo} < %s")
        par.append(hasta)
    return (" AND " + " AND ".join(cond)) if cond else "", par


@router.get("/mediciones", summary="Mediciones agregadas por hora, ambito, nodo y variable")
def mediciones(
    desde: Optional[datetime] = Query(None),
    hasta: Optional[datetime] = Query(None),
    formato: str = Query("json", pattern="^(json|csv)$"),
    _=Depends(clave_bi),
    db: psycopg.Connection = Depends(get_db),
):
    """Promedio, minimo, maximo y conteo por hora. Es la tabla de hechos
    principal del modelo de Power BI."""
    filtro, par = _limite(desde, hasta, "l.fecha_recepcion")
    filas = db.execute(
        f"""
        SELECT date_trunc('hour', l.fecha_recepcion)            AS hora,
               a.codigo                                          AS ambito,
               z.nombre                                          AS zona,
               n.codigo                                          AS nodo,
               v.codigo                                          AS variable,
               v.nombre                                          AS variable_nombre,
               um.simbolo                                        AS unidad,
               round(avg(m.valor)::numeric, 3)                   AS promedio,
               round(min(m.valor)::numeric, 3)                   AS minimo,
               round(max(m.valor)::numeric, 3)                   AS maximo,
               count(*)                                          AS muestras
        FROM medicion m
        JOIN lectura l        ON l.id = m.lectura_id
        JOIN nodo n           ON n.id = l.nodo_id
        JOIN ambito a         ON a.id = n.ambito_id
        LEFT JOIN zona_manglar z ON z.id = n.zona_id
        JOIN variable v       ON v.id = m.variable_id
        JOIN unidad_medida um ON um.id = v.unidad_id
        WHERE m.estado = TRUE AND l.estado = TRUE {filtro}
        GROUP BY 1, 2, 3, 4, 5, 6, 7
        ORDER BY 1 DESC
        LIMIT {MAX_FILAS}
        """,
        par,
    ).fetchall()
    return _respuesta(filas, formato)


@router.get("/alertas", summary="Alertas por dia, ambito, variable y nivel")
def alertas(
    desde: Optional[datetime] = Query(None),
    hasta: Optional[datetime] = Query(None),
    formato: str = Query("json", pattern="^(json|csv)$"),
    _=Depends(clave_bi),
    db: psycopg.Connection = Depends(get_db),
):
    filtro, par = _limite(desde, hasta, "al.creado")
    filas = db.execute(
        f"""
        SELECT date_trunc('day', al.creado)  AS dia,
               a.codigo                      AS ambito,
               v.codigo                      AS variable,
               v.nombre                      AS variable_nombre,
               u.nivel                       AS nivel,
               count(*)                      AS alertas,
               count(*) FILTER (WHERE al.atendida) AS atendidas
        FROM alerta al
        JOIN umbral u    ON u.id = al.umbral_id
        JOIN medicion m  ON m.id = al.medicion_id
        JOIN variable v  ON v.id = m.variable_id
        JOIN lectura l   ON l.id = m.lectura_id
        JOIN nodo n      ON n.id = l.nodo_id
        JOIN ambito a    ON a.id = n.ambito_id
        WHERE al.estado = TRUE {filtro}
        GROUP BY 1, 2, 3, 4, 5
        ORDER BY 1 DESC
        LIMIT {MAX_FILAS}
        """,
        par,
    ).fetchall()
    return _respuesta(filas, formato)


@router.get("/riego", summary="Riegos ejecutados por dia, zona y origen")
def riego(
    desde: Optional[datetime] = Query(None),
    hasta: Optional[datetime] = Query(None),
    formato: str = Query("json", pattern="^(json|csv)$"),
    _=Depends(clave_bi),
    db: psycopg.Connection = Depends(get_db),
):
    filtro, par = _limite(desde, hasta, "e.inicio")
    filas = db.execute(
        f"""
        SELECT date_trunc('day', e.inicio)         AS dia,
               zr.nombre                           AS zona_riego,
               e.origen                            AS origen,
               count(*)                            AS riegos,
               coalesce(sum(e.duracion_s), 0)      AS segundos_riego
        FROM evento_riego e
        LEFT JOIN zona_riego zr ON zr.id = e.zona_riego_id
        WHERE e.estado = TRUE {filtro}
        GROUP BY 1, 2, 3
        ORDER BY 1 DESC
        LIMIT {MAX_FILAS}
        """,
        par,
    ).fetchall()
    return _respuesta(filas, formato)


@router.get("/umbrales", summary="Umbrales vigentes por variable (dimension de referencia)")
def umbrales(
    formato: str = Query("json", pattern="^(json|csv)$"),
    _=Depends(clave_bi),
    db: psycopg.Connection = Depends(get_db),
):
    filas = db.execute(
        """
        SELECT v.codigo AS variable, v.nombre AS variable_nombre, um.simbolo AS unidad,
               u.nivel, u.minimo, u.maximo
        FROM umbral u
        JOIN variable v       ON v.id = u.variable_id
        JOIN unidad_medida um ON um.id = v.unidad_id
        WHERE u.estado = TRUE AND v.estado = TRUE
        ORDER BY v.codigo, u.nivel
        """
    ).fetchall()
    return _respuesta(filas, formato)


@router_tablero.get("", summary="URL del tablero de Power BI para insertar en el panel")
def tablero(_=Depends(requerir_permiso("dashboard", "leer"))):
    """Devuelve la URL de insercion publicada en Power BI (variable
    POWERBI_EMBED_URL). Se lee en cada peticion, de modo que cambiarla no
    exige reconstruir el frontend. Sin valor, el panel muestra instrucciones."""
    url = os.getenv("POWERBI_EMBED_URL", "").strip()
    if url and not url.startswith("https://"):
        url = ""  # solo se admiten URL HTTPS
    return {"url": url or None}
