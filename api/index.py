"""
API REST de mantención y costos de mis dos autos
Taller de Programación II - Solemne 3

tengo dos autos (Ford Explorer 2014 y Mazda 3 2018) y nunca sé qué
mantención les toca según el kilometraje, cuánto me va a costar ni qué hice
la última vez. Esta API guarda el kilometraje y las mantenciones realizadas, y
calcula qué toca, qué está vencido y cuánto cuesta lo que viene.
"""

import os
import time
from datetime import date
from typing import Literal, Optional

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

# ---------------------------------------------------------------------------
# Configuración y límites
# ---------------------------------------------------------------------------

DATABASE_URL = os.environ.get("DATABASE_URL")  # secreto configurado en Vercel

MAX_REGISTROS = 300          # tope por tabla
MAX_PETICIONES = 60          # peticiones por IP por minuto
VENTANA_SEG = 60
MAX_BODY_BYTES = 2_000
KM_MAXIMO = 600_000
MARGEN_PROXIMA_KM = 2_000    # "próxima" si faltan 2.000 km o menos

# ---------------------------------------------------------------------------
# Pautas del fabricante (fuente: manuales de cada auto, ver README)
# cada_km: intervalo; primera_km: primer cambio si es distinto al intervalo
# costo: costo estimado en CLP (repuesto + mano de obra, taller independiente)
# ---------------------------------------------------------------------------

AUTOS = {
    "mazda3": {
        "nombre": "Mazda 3 2018 2.0 Skyactiv",
        "km_inicial": 69_900,
        "fuente_pauta": "Manual del propietario Mazda3, Scheduled Maintenance (Mexico), Schedule 1, pág. 6-12 y 6-13",
        "pauta": {
            "aceite_filtro":      {"nombre": "Cambio de aceite y filtro",                  "cada_km": 10_000,  "costo": 55_000},
            "rotacion_neumaticos":{"nombre": "Rotación de neumáticos",                     "cada_km": 10_000,  "costo": 15_000},
            "inspeccion_general": {"nombre": "Inspección de frenos, dirección y neumáticos","cada_km": 10_000, "costo": 20_000},
            "filtro_aire":        {"nombre": "Cambio de filtro de aire del motor",         "cada_km": 20_000,  "costo": 25_000},
            "filtro_habitaculo":  {"nombre": "Cambio de filtro de aire del habitáculo",    "cada_km": 40_000,  "costo": 20_000},
            "liquido_frenos":     {"nombre": "Cambio de líquido de frenos",                "cada_km": 40_000,  "costo": 35_000},
            "correas_enfriamiento":{"nombre": "Inspección de correas y sistema de enfriamiento","cada_km": 40_000, "costo": 15_000},
            "filtro_combustible": {"nombre": "Cambio de filtro de combustible",            "cada_km": 60_000,  "costo": 80_000},
            "bujias":             {"nombre": "Cambio de bujías",                           "cada_km": 120_000, "costo": 90_000},
            "refrigerante":       {"nombre": "Cambio de refrigerante",                     "cada_km": 100_000, "primera_km": 200_000, "costo": 70_000},
        },
    },
    "explorer": {
        "nombre": "Ford Explorer 2014 3.5 V6",
        "km_inicial": 97_000,
        "fuente_pauta": "Ford 2014 Explorer Owner's Guide (USA), Scheduled Maintenance, Normal Schedule. El manual sudamericano remite a la guía de mantenimiento programado.",
        "pauta": {
            "aceite_filtro":      {"nombre": "Cambio de aceite y filtro",                  "cada_km": 10_000,  "costo": 85_000},
            "rotacion_neumaticos":{"nombre": "Rotación de neumáticos",                     "cada_km": 10_000,  "costo": 15_000},
            "inspeccion_general": {"nombre": "Inspección multipunto",                      "cada_km": 10_000,  "costo": 20_000},
            "filtro_habitaculo":  {"nombre": "Cambio de filtro de aire del habitáculo",    "cada_km": 32_000,  "costo": 25_000},
            "filtro_aire":        {"nombre": "Cambio de filtro de aire del motor",         "cada_km": 48_000,  "costo": 30_000},
            "bujias":             {"nombre": "Cambio de bujías",                           "cada_km": 160_000, "costo": 250_000},
            "correa_accesorios":  {"nombre": "Inspección de correa de accesorios",         "cada_km": 160_000, "costo": 15_000},
            "refrigerante":       {"nombre": "Cambio de refrigerante",                     "cada_km": 80_000,  "primera_km": 160_000, "costo": 90_000},
            "aceite_transmision": {"nombre": "Cambio de aceite de transmisión automática", "cada_km": 240_000, "costo": 180_000},
        },
    },
}

Auto = Literal["mazda3", "explorer"]
TODOS_ITEMS = sorted({k for a in AUTOS.values() for k in a["pauta"]})

app = FastAPI(title="API de mantención de mis autos", version="1.0.0", docs_url="/docs", redoc_url=None)

# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------

_tablas_listas = False


def conectar():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL no configurada")
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=10)


def preparar_tablas():
    """Crea las tablas la primera vez y carga el kilometraje inicial de cada auto."""
    global _tablas_listas
    if _tablas_listas:
        return
    with conectar() as con:
        con.execute(
            """CREATE TABLE IF NOT EXISTS mantenciones (
                id SERIAL PRIMARY KEY,
                auto VARCHAR(20) NOT NULL,
                item VARCHAR(40) NOT NULL,
                km INTEGER NOT NULL,
                fecha DATE NOT NULL,
                costo INTEGER NOT NULL,
                taller VARCHAR(60) NOT NULL DEFAULT ''
            )"""
        )
        con.execute(
            """CREATE TABLE IF NOT EXISTS lecturas (
                id SERIAL PRIMARY KEY,
                auto VARCHAR(20) NOT NULL,
                km INTEGER NOT NULL,
                fecha DATE NOT NULL
            )"""
        )
        con.execute(
            """CREATE TABLE IF NOT EXISTS limite_peticiones (
                ip VARCHAR(64) NOT NULL,
                ventana BIGINT NOT NULL,
                cantidad INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (ip, ventana)
            )"""
        )
        if con.execute("SELECT COUNT(*) AS n FROM lecturas").fetchone()["n"] == 0:
            cur = con.cursor()
            cur.executemany(
                "INSERT INTO lecturas (auto, km, fecha) VALUES (%s, %s, %s)",
                [(a, d["km_inicial"], date.today()) for a, d in AUTOS.items()],
            )
            cur.executemany(
                """INSERT INTO mantenciones (auto, item, km, fecha, costo, taller)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                [
                    ("mazda3", "aceite_filtro", 60_000, date(2025, 12, 10), 52_000, "Taller de ejemplo"),
                    ("explorer", "aceite_filtro", 90_000, date(2026, 6, 15), 82_000, "Taller de ejemplo"),
                ],
            )
    _tablas_listas = True


def km_actual(con, auto: str) -> int:
    fila = con.execute(
        """SELECT GREATEST(
               COALESCE((SELECT MAX(km) FROM lecturas WHERE auto = %s), 0),
               COALESCE((SELECT MAX(km) FROM mantenciones WHERE auto = %s), 0)
           ) AS km""",
        (auto, auto),
    ).fetchone()
    return fila["km"] or AUTOS[auto]["km_inicial"]


# ---------------------------------------------------------------------------
# Lógica del problema: qué mantención toca y cuánto cuesta
# ---------------------------------------------------------------------------

def calcular_plan(con, auto: str, dentro_de_km: int) -> dict:
    km = km_actual(con, auto)
    filas = con.execute(
        """SELECT item, MAX(km) AS ultimo_km FROM mantenciones
           WHERE auto = %s GROUP BY item""",
        (auto,),
    ).fetchall()
    ultimos = {f["item"]: f["ultimo_km"] for f in filas}
    gastos = con.execute(
        "SELECT item, costo FROM mantenciones WHERE auto = %s ORDER BY km DESC, id DESC", (auto,)
    ).fetchall()
    costo_real = {}
    for g in gastos:  # el más reciente de cada ítem
        costo_real.setdefault(g["item"], g["costo"])

    items = []
    for clave, p in AUTOS[auto]["pauta"].items():
        primera = p.get("primera_km", p["cada_km"])
        if clave in ultimos:
            proximo = ultimos[clave] + p["cada_km"]
            base = "registro"
        elif km < primera:
            proximo = primera
            base = "pauta (aún no corresponde el primero)"
        else:
            # Sin registro: se supone hecho en el último hito de la pauta
            hechos = (km - primera) // p["cada_km"]
            ultimo_hito = primera + hechos * p["cada_km"]
            proximo = ultimo_hito + p["cada_km"]
            base = f"supuesto: hecho a los {ultimo_hito:,} km (no hay registro)".replace(",", ".")
        restantes = proximo - km
        if restantes <= 0:
            estado = "vencida"
        elif restantes <= MARGEN_PROXIMA_KM:
            estado = "proxima"
        else:
            estado = "al_dia"
        costo = costo_real.get(clave, p["costo"])
        items.append({
            "item": clave,
            "descripcion": p["nombre"],
            "cada_km": p["cada_km"],
            "ultimo_registrado_km": ultimos.get(clave),
            "proximo_km": proximo,
            "km_restantes": restantes,
            "estado": estado,
            "costo_estimado": costo,
            "costo_basado_en": "último gasto real" if clave in costo_real else "estimación referencial",
            "calculado_desde": base,
        })
    items.sort(key=lambda i: i["km_restantes"])
    en_rango = [i for i in items if i["km_restantes"] <= dentro_de_km]
    return {
        "auto": auto,
        "nombre": AUTOS[auto]["nombre"],
        "km_actual": km,
        "fuente_pauta": AUTOS[auto]["fuente_pauta"],
        "resumen": {
            "vencidas": sum(1 for i in items if i["estado"] == "vencida"),
            "proximas": sum(1 for i in items if i["estado"] == "proxima"),
            f"costo_proximos_{dentro_de_km}_km": sum(i["costo_estimado"] for i in en_rango),
            "proxima_mantencion_km": items[0]["proximo_km"] if items else None,
            "que_hacer_en_la_proxima": [
                i["descripcion"] for i in items if items and i["proximo_km"] == items[0]["proximo_km"]
            ],
        },
        "plan": items,
    }


def fila_mantencion(f: dict) -> dict:
    return {
        "id": f["id"],
        "auto": f["auto"],
        "item": f["item"],
        "descripcion": AUTOS.get(f["auto"], {}).get("pauta", {}).get(f["item"], {}).get("nombre"),
        "km": f["km"],
        "fecha": f["fecha"].isoformat(),
        "costo": f["costo"],
        "taller": f["taller"],
    }


def fila_lectura(f: dict) -> dict:
    return {"id": f["id"], "auto": f["auto"], "km": f["km"], "fecha": f["fecha"].isoformat()}


# ---------------------------------------------------------------------------
# Modelos y validación
# ---------------------------------------------------------------------------

def _validar_fecha(v):
    if v is None:
        return v
    if v > date.today():
        raise ValueError("no puede ser una fecha futura")
    if v.year < 2014:
        raise ValueError("no puede ser anterior a 2014")
    return v


def _limpiar_texto(v):
    return v if v is None else " ".join(v.split())


class MantencionCompleta(BaseModel):
    """POST y PUT: todos los campos obligatorios salvo taller."""
    model_config = ConfigDict(extra="forbid")
    auto: Auto
    item: str = Field(min_length=3, max_length=40)
    km: int = Field(ge=0, le=KM_MAXIMO)
    fecha: date
    costo: int = Field(ge=0, le=5_000_000)
    taller: str = Field(default="", max_length=60)

    _v_fecha = field_validator("fecha")(_validar_fecha)
    _v_taller = field_validator("taller")(_limpiar_texto)


class MantencionParcial(BaseModel):
    """PATCH: todos opcionales, mismas reglas."""
    model_config = ConfigDict(extra="forbid")
    auto: Optional[Auto] = None
    item: Optional[str] = Field(default=None, min_length=3, max_length=40)
    km: Optional[int] = Field(default=None, ge=0, le=KM_MAXIMO)
    fecha: Optional[date] = None
    costo: Optional[int] = Field(default=None, ge=0, le=5_000_000)
    taller: Optional[str] = Field(default=None, max_length=60)

    _v_fecha = field_validator("fecha")(_validar_fecha)
    _v_taller = field_validator("taller")(_limpiar_texto)


class LecturaNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")
    auto: Auto
    km: int = Field(ge=0, le=KM_MAXIMO)
    fecha: date

    _v_fecha = field_validator("fecha")(_validar_fecha)


def km_invalido(con, auto: str, km: int, excluir_id: int = 0) -> Optional[JSONResponse]:
    """Regla: una mantención no puede estar más de 20.000 km por sobre el kilometraje registrado."""
    fila = con.execute(
        """SELECT GREATEST(
               COALESCE((SELECT MAX(km) FROM lecturas WHERE auto = %s), 0),
               COALESCE((SELECT MAX(km) FROM mantenciones WHERE auto = %s AND id <> %s), 0)
           ) AS km""",
        (auto, auto, excluir_id),
    ).fetchone()
    actual = fila["km"] or AUTOS[auto]["km_inicial"]
    if km > actual + 20_000:
        return error(400, "Datos inválidos.", [{
            "campo": "km",
            "problema": f"{km} km supera en más de 20000 km lo registrado para {auto} ({actual} km); registre primero una lectura",
        }])
    return None


def item_invalido(auto: str, item: str) -> Optional[JSONResponse]:
    """Regla cruzada: el ítem debe existir en la pauta de ESE auto."""
    if item not in AUTOS[auto]["pauta"]:
        return error(400, "Datos inválidos.", [{
            "campo": "item",
            "problema": f"'{item}' no está en la pauta de {auto}; opciones: " + ", ".join(AUTOS[auto]["pauta"]),
        }])
    return None


# ---------------------------------------------------------------------------
# Errores uniformes (sin detalles internos)
# ---------------------------------------------------------------------------

def error(status: int, mensaje: str, detalles=None) -> JSONResponse:
    cuerpo = {"error": mensaje}
    if detalles:
        cuerpo["detalles"] = detalles
    return JSONResponse(status_code=status, content=cuerpo)


def traducir(e: dict) -> str:
    tipo = e.get("type", "")
    ctx = e.get("ctx", {}) or {}
    if tipo == "missing":
        return "es obligatorio"
    if tipo == "extra_forbidden":
        return "no es un campo permitido"
    if tipo == "literal_error":
        return "valor no permitido; opciones: " + str(ctx.get("expected", "")).replace("'", "").replace(" or ", ", ")
    if tipo == "string_too_short":
        return f"debe tener al menos {ctx.get('min_length')} caracteres"
    if tipo == "string_too_long":
        return f"debe tener como máximo {ctx.get('max_length')} caracteres"
    if tipo in ("greater_than_equal", "greater_than"):
        return f"debe ser mayor o igual a {ctx.get('ge', ctx.get('gt'))}"
    if tipo in ("less_than_equal", "less_than"):
        return f"debe ser menor o igual a {ctx.get('le', ctx.get('lt'))}"
    if tipo.startswith("int_"):
        return "debe ser un número entero"
    if tipo.startswith("date_"):
        return "debe ser una fecha con formato AAAA-MM-DD"
    if tipo.startswith("string_"):
        return "debe ser texto"
    if tipo == "value_error":
        return str(ctx.get("error", "valor inválido"))
    return "valor inválido"


@app.exception_handler(RequestValidationError)
async def validacion_400(request: Request, exc: RequestValidationError):
    detalles = []
    for e in exc.errors():
        if e.get("type") == "json_invalid":
            return error(400, "El cuerpo no es un JSON válido.")
        campo = ".".join(str(p) for p in e.get("loc", []) if p not in ("body", "query", "path"))
        detalles.append({"campo": campo or "cuerpo", "problema": traducir(e)})
    return error(400, "Datos inválidos.", detalles)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return error(404, "Ruta no encontrada. Revise / para ver las rutas disponibles.")
    if exc.status_code == 405:
        return error(405, f"Método {request.method} no permitido en esta ruta.")
    return error(exc.status_code, "Error en la petición.")


@app.exception_handler(Exception)
async def error_interno(request: Request, exc: Exception):
    return error(500, "Error interno. Intente nuevamente más tarde.")


# ---------------------------------------------------------------------------
# Protección contra abuso: límite de peticiones (429) y tamaño del cuerpo
# ---------------------------------------------------------------------------

def ip_cliente(request: Request) -> str:
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    ip = ip or request.headers.get("x-real-ip", "") or (request.client.host if request.client else "")
    return (ip or "desconocida")[:64]


@app.middleware("http")
async def proteccion(request: Request, call_next):
    ruta = request.scope.get("path", "")
    for prefijo in ("/api/index.py", "/api/index"):
        if ruta == prefijo or ruta.startswith(prefijo + "/"):
            request.scope["path"] = ruta[len(prefijo):] or "/"
            break
    import urllib.parse as up
    qs = up.parse_qsl(request.scope.get("query_string", b"").decode(), keep_blank_values=True)
    ruta_real = next((v for k, v in qs if k == "__ruta"), None)
    if ruta_real is not None:
        request.scope["path"] = "/" + ruta_real.lstrip("/")
        request.scope["query_string"] = up.urlencode([(k, v) for k, v in qs if k != "__ruta"]).encode()
    largo = request.headers.get("content-length")
    if largo and largo.isdigit() and int(largo) > MAX_BODY_BYTES:
        return error(413, f"El cuerpo supera el máximo de {MAX_BODY_BYTES} bytes.")
    try:
        preparar_tablas()
        ventana = int(time.time()) // VENTANA_SEG
        with conectar() as con:
            fila = con.execute(
                """INSERT INTO limite_peticiones (ip, ventana, cantidad) VALUES (%s, %s, 1)
                   ON CONFLICT (ip, ventana)
                   DO UPDATE SET cantidad = limite_peticiones.cantidad + 1
                   RETURNING cantidad""",
                (ip_cliente(request), ventana),
            ).fetchone()
            if ventana % 10 == 0:
                con.execute("DELETE FROM limite_peticiones WHERE ventana < %s", (ventana - 1,))
    except Exception:
        return error(503, "Servicio no disponible por el momento.")
    if fila["cantidad"] > MAX_PETICIONES:
        resp = error(429, f"Demasiadas peticiones. Máximo {MAX_PETICIONES} por minuto.")
        resp.headers["Retry-After"] = str(VENTANA_SEG)
        return resp
    return await call_next(request)


# ---------------------------------------------------------------------------
# Rutas: presentación y autos
# ---------------------------------------------------------------------------

@app.get("/")
def inicio(request: Request):
    base = str(request.base_url).rstrip("/")
    return {
        "nombre": "API de mantención y costos de mis autos",
        "descripcion": "Guarda el kilometraje y las mantenciones de un Ford Explorer 2014 y un Mazda 3, "
                       "y calcula según la pauta del fabricante qué toca, qué está vencido y cuánto cuesta.",
        "rutas": {
            "GET /": "Esta presentación",
            "GET /autos": "Los dos autos con su kilometraje actual y su próxima mantención",
            "GET /autos/{auto}/plan": "Plan del fabricante según el km actual: estado y costo de cada ítem (?dentro_de_km=10000)",
            "GET /mantenciones": "Lista mantenciones realizadas (filtros: ?auto=, ?item=)",
            "GET /mantenciones/{id}": "Obtiene una mantención",
            "POST /mantenciones": "Registra una mantención",
            "PUT /mantenciones/{id}": "Reemplaza una mantención",
            "PATCH /mantenciones/{id}": "Modifica algunos campos",
            "DELETE /mantenciones/{id}": "Elimina una mantención",
            "GET /lecturas": "Historial de kilometraje (filtro: ?auto=)",
            "POST /lecturas": "Registra el kilometraje actual de un auto",
            "DELETE /lecturas/{id}": "Elimina una lectura de kilometraje",
        },
        "prueba_en_el_navegador": [
            f"{base}/autos",
            f"{base}/autos/explorer/plan",
            f"{base}/autos/mazda3/plan?dentro_de_km=20000",
            f"{base}/mantenciones",
            f"{base}/mantenciones/1",
            f"{base}/mantenciones?auto=mazda3",
            f"{base}/lecturas?auto=explorer",
        ],
        "autos_validos": list(AUTOS),
        "items_por_auto": {a: list(d["pauta"]) for a, d in AUTOS.items()},
        "limites": {"peticiones_por_minuto": MAX_PETICIONES, "max_registros_por_tabla": MAX_REGISTROS},
    }


@app.get("/autos")
def listar_autos():
    salida = []
    with conectar() as con:
        for auto in AUTOS:
            plan = calcular_plan(con, auto, 10_000)
            salida.append({
                "auto": auto,
                "nombre": plan["nombre"],
                "km_actual": plan["km_actual"],
                "vencidas": plan["resumen"]["vencidas"],
                "proxima_mantencion_km": plan["resumen"]["proxima_mantencion_km"],
                "que_hacer_en_la_proxima": plan["resumen"]["que_hacer_en_la_proxima"],
                "costo_proximos_10000_km": plan["resumen"]["costo_proximos_10000_km"],
                "plan_completo": f"/autos/{auto}/plan",
            })
    return {"total": len(salida), "autos": salida}


@app.get("/autos/{auto}/plan")
def plan_auto(auto: Auto, dentro_de_km: int = Query(default=10_000, ge=1_000, le=100_000)):
    with conectar() as con:
        return calcular_plan(con, auto, dentro_de_km)


# ---------------------------------------------------------------------------
# Rutas: mantenciones (CRUD completo)
# ---------------------------------------------------------------------------

@app.get("/mantenciones")
def listar_mantenciones(auto: Optional[Auto] = None, item: Optional[str] = Query(default=None, max_length=40)):
    sql, params, filtros = "SELECT * FROM mantenciones", [], []
    if auto:
        filtros.append("auto = %s"); params.append(auto)
    if item:
        filtros.append("item = %s"); params.append(item)
    if filtros:
        sql += " WHERE " + " AND ".join(filtros)
    sql += " ORDER BY auto, km DESC"
    with conectar() as con:
        filas = con.execute(sql, params).fetchall()
    datos = [fila_mantencion(f) for f in filas]
    return {"total": len(datos), "gasto_total": sum(d["costo"] for d in datos), "mantenciones": datos}


@app.get("/mantenciones/{id}")
def obtener_mantencion(id: int):
    with conectar() as con:
        fila = con.execute("SELECT * FROM mantenciones WHERE id = %s", (id,)).fetchone()
    if not fila:
        return error(404, f"No existe la mantención con id {id}.")
    return fila_mantencion(fila)


@app.post("/mantenciones", status_code=201)
def crear_mantencion(m: MantencionCompleta):
    if (r := item_invalido(m.auto, m.item)):
        return r
    with conectar() as con:
        if con.execute("SELECT COUNT(*) AS n FROM mantenciones").fetchone()["n"] >= MAX_REGISTROS:
            return error(400, f"Se alcanzó el máximo de {MAX_REGISTROS} mantenciones.")
        if (r := km_invalido(con, m.auto, m.km)):
            return r
        fila = con.execute(
            """INSERT INTO mantenciones (auto, item, km, fecha, costo, taller)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING *""",
            (m.auto, m.item, m.km, m.fecha, m.costo, m.taller),
        ).fetchone()
    return JSONResponse(status_code=201, content=fila_mantencion(fila))


@app.put("/mantenciones/{id}")
def reemplazar_mantencion(id: int, m: MantencionCompleta):
    if (r := item_invalido(m.auto, m.item)):
        return r
    with conectar() as con:
        if (r := km_invalido(con, m.auto, m.km, id)):
            return r
        fila = con.execute(
            """UPDATE mantenciones SET auto=%s, item=%s, km=%s, fecha=%s, costo=%s, taller=%s
               WHERE id=%s RETURNING *""",
            (m.auto, m.item, m.km, m.fecha, m.costo, m.taller, id),
        ).fetchone()
    if not fila:
        return error(404, f"No existe la mantención con id {id}.")
    return fila_mantencion(fila)


@app.patch("/mantenciones/{id}")
def modificar_mantencion(id: int, cambios: MantencionParcial):
    datos = cambios.model_dump(exclude_unset=True)
    if not datos:
        return error(400, "Debe enviar al menos un campo para modificar.")
    if any(v is None for v in datos.values()):
        return error(400, "Los campos enviados no pueden ser null.")
    with conectar() as con:
        actual = con.execute("SELECT * FROM mantenciones WHERE id = %s", (id,)).fetchone()
        if not actual:
            return error(404, f"No existe la mantención con id {id}.")
        if (r := item_invalido(datos.get("auto", actual["auto"]), datos.get("item", actual["item"]))):
            return r
        if (r := km_invalido(con, datos.get("auto", actual["auto"]), datos.get("km", actual["km"]), id)):
            return r
        columnas = ", ".join(f"{k} = %s" for k in datos)  # claves limitadas por el modelo
        fila = con.execute(
            f"UPDATE mantenciones SET {columnas} WHERE id = %s RETURNING *", (*datos.values(), id)
        ).fetchone()
    return fila_mantencion(fila)


@app.delete("/mantenciones/{id}")
def eliminar_mantencion(id: int):
    with conectar() as con:
        fila = con.execute("DELETE FROM mantenciones WHERE id = %s RETURNING id", (id,)).fetchone()
    if not fila:
        return error(404, f"No existe la mantención con id {id}.")
    return {"mensaje": f"Mantención {id} eliminada."}


# ---------------------------------------------------------------------------
# Rutas: lecturas de kilometraje (registro activo)
# ---------------------------------------------------------------------------

@app.get("/lecturas")
def listar_lecturas(auto: Optional[Auto] = None):
    with conectar() as con:
        if auto:
            filas = con.execute("SELECT * FROM lecturas WHERE auto = %s ORDER BY km DESC", (auto,)).fetchall()
        else:
            filas = con.execute("SELECT * FROM lecturas ORDER BY auto, km DESC").fetchall()
    return {"total": len(filas), "lecturas": [fila_lectura(f) for f in filas]}


@app.get("/lecturas/{id}")
def obtener_lectura(id: int):
    with conectar() as con:
        fila = con.execute("SELECT * FROM lecturas WHERE id = %s", (id,)).fetchone()
    if not fila:
        return error(404, f"No existe la lectura con id {id}.")
    return fila_lectura(fila)


@app.post("/lecturas", status_code=201)
def crear_lectura(l: LecturaNueva):
    with conectar() as con:
        if con.execute("SELECT COUNT(*) AS n FROM lecturas").fetchone()["n"] >= MAX_REGISTROS:
            return error(400, f"Se alcanzó el máximo de {MAX_REGISTROS} lecturas.")
        actual = km_actual(con, l.auto)
        if l.km < actual:
            return error(400, "Datos inválidos.", [{
                "campo": "km",
                "problema": f"el odómetro no retrocede: el {l.auto} ya registra {actual} km",
            }])
        if l.km - actual > 20_000:
            return error(400, "Datos inválidos.", [{
                "campo": "km",
                "problema": f"salto de {l.km - actual} km respecto a la última lectura; máximo 20000 por registro",
            }])
        fila = con.execute(
            "INSERT INTO lecturas (auto, km, fecha) VALUES (%s, %s, %s) RETURNING *",
            (l.auto, l.km, l.fecha),
        ).fetchone()
        plan = calcular_plan(con, l.auto, 10_000)
    cuerpo = fila_lectura(fila)
    cuerpo["alertas"] = [
        f"{i['descripcion']}: {'vencida hace ' + str(-i['km_restantes']) + ' km' if i['estado'] == 'vencida' else 'faltan ' + str(i['km_restantes']) + ' km'}"
        for i in plan["plan"] if i["estado"] in ("vencida", "proxima")
    ]
    return JSONResponse(status_code=201, content=cuerpo)


@app.delete("/lecturas/{id}")
def eliminar_lectura(id: int):
    with conectar() as con:
        fila = con.execute("DELETE FROM lecturas WHERE id = %s RETURNING id", (id,)).fetchone()
    if not fila:
        return error(404, f"No existe la lectura con id {id}.")
    return {"mensaje": f"Lectura {id} eliminada."}
