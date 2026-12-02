# API de mantención y costos de mis autos

> ## 🔗 Cómo acceder a la API
>
> **URL base:** **[https://manutenci-n-autos-api.vercel.app/](https://manutenci-n-autos-api.vercel.app/)**
> Publicada en **Vercel** (Python + FastAPI), con base de datos **PostgreSQL en Neon**.
> No requiere instalar nada ni iniciar sesión: pegue estas URL en la barra de direcciones de cualquier navegador.
>
> | Qué ver | URL |
> |---|---|
> | Presentación y lista de rutas | https://manutenci-n-autos-api.vercel.app/ |
> | Los dos autos y su próxima mantención | https://manutenci-n-autos-api.vercel.app/autos |
> | Plan del fabricante del Explorer | https://manutenci-n-autos-api.vercel.app/autos/explorer/plan |
> | Plan del Mazda, costos de los próximos 20.000 km | https://manutenci-n-autos-api.vercel.app/autos/mazda3/plan?dentro_de_km=20000 |
> | Listado de mantenciones | https://manutenci-n-autos-api.vercel.app/mantenciones |
> | Una mantención | https://manutenci-n-autos-api.vercel.app/mantenciones/1 |
> | Filtro por auto | https://manutenci-n-autos-api.vercel.app/mantenciones?auto=mazda3 |
> | Historial de kilometraje | https://manutenci-n-autos-api.vercel.app/lecturas?auto=explorer |

---

## Integrante

| Nombre completo |
|---|---|
| Héctor Luis Rojas Reyes |

Asignatura: Taller de Programación II · Docente: Guillermo Fuentes Jaque · Solemne 3

---

## El problema

**1. ¿Cuál es el problema?**
Tengo dos autos: un Ford Explorer 2014 (unos 97.000 km) y un Mazda 3 2018 (unos 69.900 km). Nunca sé qué mantención les toca según el kilometraje: el taller me dice lo que quiere hacer y yo no tengo cómo comprobar si corresponde. La pauta del fabricante está en manuales de casi 600 páginas cada uno, distinta para cada marca, y no anoto qué se hizo ni cuánto costó. El resultado es que se me pasan mantenciones (por ejemplo, el filtro de aire o el líquido de frenos), pago cosas que no tocaban y los gastos me llegan de sorpresa.

**2. ¿A quién afecta?**
A mí, que uso y mantengo los dos autos.

**3. ¿Qué datos hay que guardar o consultar?**
- El **kilometraje** de cada auto cada vez que lo reviso (lecturas del odómetro).
- Cada **mantención realizada**: auto, qué se hizo, a qué kilometraje, fecha, costo y taller.
- La **pauta del fabricante** de cada auto: qué ítem se hace y cada cuántos kilómetros, con su costo estimado.

Con eso la API calcula qué toca en la próxima mantención, qué está vencido y cuánto voy a gastar en los próximos kilómetros.

**4. ¿Por qué una API?**
Para consultarla desde el celular antes de ir al taller (basta abrir `/autos` en el navegador), y para que después la usen otros programas: un atajo de iPhone que registre el kilometraje con un toque, una planilla que lea `/mantenciones` para llevar el gasto anual, o el panel de la casa mostrando cuándo toca la próxima mantención.

> Privacidad: no se publican patentes, VIN ni datos personales. Los talleres y los registros de ejemplo son ficticios.

---

## Recursos y campos

### Recurso principal: `/mantenciones` (CRUD completo)

| Campo | Tipo | Reglas de validación |
|---|---|---|
| `id` | entero | Lo asigna la base. No se envía. |
| `auto` | categoría | Obligatorio. `mazda3` o `explorer`. |
| `item` | categoría (texto) | Obligatorio. Debe existir en la pauta **de ese auto** (ver tabla de pautas). Ej.: `aceite_filtro`. |
| `km` | entero | Obligatorio. Entre 0 y 600.000, y no más de 20.000 km sobre el kilometraje registrado del auto. |
| `fecha` | fecha `AAAA-MM-DD` | Obligatorio. No puede ser futura ni anterior a 2014. |
| `costo` | entero (CLP) | Obligatorio. Entre 0 y 5.000.000. |
| `taller` | texto | Opcional. Máximo 60 caracteres. |

La respuesta agrega `descripcion` (nombre del ítem según la pauta). No se aceptan campos extra.

### Recurso secundario: `/lecturas` (registro activo del kilometraje)

| Campo | Tipo | Reglas |
|---|---|---|
| `id` | entero | Lo asigna la base. |
| `auto` | categoría | `mazda3` o `explorer`. |
| `km` | entero | No puede ser menor al último kilometraje registrado (el odómetro no retrocede) ni saltar más de 20.000 km. |
| `fecha` | fecha | No futura. |

Al registrar una lectura, la respuesta trae `alertas` con las mantenciones vencidas o próximas.

---

## Pautas del fabricante usadas

**Mazda 3**: Manual del propietario Mazda3, *Scheduled Maintenance (Mexico), Schedule 1* (págs. 6-12 y 6-13), la pauta en kilómetros. Se usó el manual 2017, que tiene la misma generación y motor que el 2018.

**Ford Explorer 2014**: el manual del propietario sudamericano remite a una guía de mantenimiento aparte, así que se usó el *Normal Schedule* del Ford 2014 Explorer Owner's Guide (EE.UU.), convertido a km. Para el aceite se usan 10.000 km, aunque el monitor de vida del aceite de Ford admite hasta 16.000 km o un año.

| Ítem (`item`) | Mazda 3 | Explorer | Costo estimado Mazda / Explorer |
|---|---|---|---|
| `aceite_filtro` | cada 10.000 km | cada 10.000 km | $55.000 / $85.000 |
| `rotacion_neumaticos` | cada 10.000 km | cada 10.000 km | $15.000 / $15.000 |
| `inspeccion_general` | cada 10.000 km | cada 10.000 km | $20.000 / $20.000 |
| `filtro_aire` | cada 20.000 km | cada 48.000 km | $25.000 / $30.000 |
| `filtro_habitaculo` | cada 40.000 km | cada 32.000 km | $20.000 / $25.000 |
| `liquido_frenos` | cada 40.000 km | — | $35.000 |
| `correas_enfriamiento` | inspección cada 40.000 km | — | $15.000 |
| `filtro_combustible` | cada 60.000 km | — | $80.000 |
| `bujias` | cada 120.000 km | cada 160.000 km | $90.000 / $250.000 |
| `correa_accesorios` | — | inspección cada 160.000 km | $15.000 |
| `refrigerante` | primero a 200.000 km, luego cada 100.000 | primero a 160.000 km, luego cada 80.000 | $70.000 / $90.000 |
| `aceite_transmision` | — | cada 240.000 km | $180.000 |

Los costos son **estimaciones referenciales** (repuesto y mano de obra en taller independiente). Cuando se registra un gasto real de un ítem, el plan usa ese costo en vez de la estimación.

---

## Lógica propia del problema

`GET /autos/{auto}/plan` toma el kilometraje actual (el mayor entre lecturas y mantenciones) y para cada ítem de la pauta calcula:

- **`proximo_km`**: última vez registrada + intervalo. Si no hay registro, supone que se hizo en el último hito de la pauta y lo indica en `calculado_desde`.
- **`km_restantes`** y **`estado`**: `vencida` (ya pasó), `proxima` (faltan 2.000 km o menos) o `al_dia`.
- **`costo_estimado`**: último gasto real de ese ítem o la estimación.
- **Resumen**: cuántas vencidas, qué hacer en la próxima mantención y **cuánto costará todo lo que toca en los próximos N km** (`?dentro_de_km=`, entre 1.000 y 100.000).

`GET /autos` muestra el resumen de ambos autos de un vistazo. `GET /mantenciones` entrega el `gasto_total` según los filtros.

---

## Endpoints

| Método | Ruta | Qué hace | Respuesta |
|---|---|---|---|
| GET | `/` | Presenta la API y sus rutas | 200 |
| GET | `/autos` | Resumen de ambos autos | 200 |
| GET | `/autos/{auto}/plan` | Plan del fabricante con estados y costos | 200 / 400 |
| GET | `/mantenciones` | Lista (filtros `?auto=`, `?item=`) con gasto total | 200 / 400 |
| GET | `/mantenciones/{id}` | Obtiene una | 200 / 404 |
| POST | `/mantenciones` | Registra una mantención | 201 / 400 |
| PUT | `/mantenciones/{id}` | Reemplaza todos los campos | 200 / 400 / 404 |
| PATCH | `/mantenciones/{id}` | Modifica los campos enviados | 200 / 400 / 404 |
| DELETE | `/mantenciones/{id}` | Elimina | 200 / 404 |
| GET | `/lecturas` | Historial de km (filtro `?auto=`) | 200 |
| GET | `/lecturas/{id}` | Obtiene una lectura | 200 / 404 |
| POST | `/lecturas` | Registra el km actual y devuelve alertas | 201 / 400 |
| DELETE | `/lecturas/{id}` | Elimina una lectura | 200 / 404 |
| otro | método no soportado en una ruta existente (ej. `DELETE /mantenciones`) | — | 405 |
| cualquiera | más de 60 peticiones por minuto desde la misma IP | — | 429 |

---

## Ejemplos de uso

Los ejemplos con `curl` son para macOS, Linux o Git Bash. En Windows use los de **PowerShell** que están al final de esta sección.
Ejecútelos **en orden**: el POST de mantención crea el registro `id 3`, que luego usan PUT, PATCH y DELETE.

### GET: plan del Mazda
```bash
curl https://TU-PROYECTO.vercel.app/autos/mazda3/plan
```
Respuesta (200, recortada):
```json
{"auto":"mazda3","nombre":"Mazda 3 2018 2.0 Skyactiv","km_actual":69900,
 "resumen":{"vencidas":0,"proximas":3,"costo_proximos_10000_km":87000,"proxima_mantencion_km":70000,
   "que_hacer_en_la_proxima":["Cambio de aceite y filtro","Rotación de neumáticos","Inspección de frenos, dirección y neumáticos"]},
 "plan":[{"item":"aceite_filtro","descripcion":"Cambio de aceite y filtro","cada_km":10000,"ultimo_registrado_km":60000,
   "proximo_km":70000,"km_restantes":100,"estado":"proxima","costo_estimado":52000,"costo_basado_en":"último gasto real","calculado_desde":"registro"}, "..."]}
```

### POST: registrar kilometraje (con alertas)
```bash
curl -X POST https://TU-PROYECTO.vercel.app/lecturas \
  -H "Content-Type: application/json" \
  -d '{"auto":"mazda3","km":70100,"fecha":"2026-12-01"}'
```
Respuesta (201):
```json
{"id":3,"auto":"mazda3","km":70100,"fecha":"2026-12-01","alertas":["Cambio de aceite y filtro: vencida hace 100 km"]}
```

### POST: registrar una mantención
```bash
curl -X POST https://TU-PROYECTO.vercel.app/mantenciones \
  -H "Content-Type: application/json" \
  -d '{"auto":"explorer","item":"filtro_aire","km":96500,"fecha":"2026-11-20","costo":32000,"taller":"Taller de ejemplo"}'
```
Respuesta (201):
```json
{"id":3,"auto":"explorer","item":"filtro_aire","descripcion":"Cambio de filtro de aire del motor","km":96500,"fecha":"2026-11-20","costo":32000,"taller":"Taller de ejemplo"}
```

### PUT: reemplazar
```bash
curl -X PUT https://TU-PROYECTO.vercel.app/mantenciones/3 \
  -H "Content-Type: application/json" \
  -d '{"auto":"explorer","item":"filtro_habitaculo","km":96500,"fecha":"2026-11-20","costo":28000,"taller":"Otro taller"}'
```
Respuesta (200):
```json
{"id":3,"auto":"explorer","item":"filtro_habitaculo","descripcion":"Cambio de filtro de aire del habitáculo","km":96500,"fecha":"2026-11-20","costo":28000,"taller":"Otro taller"}
```

### PATCH: corregir solo el costo
```bash
curl -X PATCH https://TU-PROYECTO.vercel.app/mantenciones/3 \
  -H "Content-Type: application/json" \
  -d '{"costo":30000}'
```
Respuesta (200):
```json
{"id":3,"auto":"explorer","item":"filtro_habitaculo","descripcion":"Cambio de filtro de aire del habitáculo","km":96500,"fecha":"2026-11-20","costo":30000,"taller":"Otro taller"}
```

### DELETE: eliminar
```bash
curl -X DELETE https://TU-PROYECTO.vercel.app/mantenciones/3
```
```json
{"mensaje":"Mantención 3 eliminada."}
```

### Errores de validación (400)
```bash
curl -X POST https://TU-PROYECTO.vercel.app/mantenciones \
  -H "Content-Type: application/json" \
  -d '{"auto":"mazda3","item":"aceite_transmision","km":70000,"fecha":"2026-11-20","costo":1}'
```
```json
{"error":"Datos inválidos.","detalles":[{"campo":"item","problema":"'aceite_transmision' no está en la pauta de mazda3; opciones: aceite_filtro, rotacion_neumaticos, inspeccion_general, filtro_aire, filtro_habitaculo, liquido_frenos, correas_enfriamiento, filtro_combustible, bujias, refrigerante"}]}
```
```bash
curl -X POST https://TU-PROYECTO.vercel.app/lecturas \
  -H "Content-Type: application/json" \
  -d '{"auto":"mazda3","km":60000,"fecha":"2026-12-01"}'
```
```json
{"error":"Datos inválidos.","detalles":[{"campo":"km","problema":"el odómetro no retrocede: el mazda3 ya registra 69900 km"}]}
```

### Método no permitido (405)
```bash
curl -X DELETE https://TU-PROYECTO.vercel.app/mantenciones
```
```json
{"error":"Método DELETE no permitido en esta ruta."}
```

### Los mismos ejemplos en PowerShell (Windows)
```powershell
$api = "https://TU-PROYECTO.vercel.app"

# GET
Invoke-RestMethod "$api/autos/mazda3/plan"

# POST lectura
Invoke-RestMethod -Method Post -Uri "$api/lecturas" -ContentType "application/json" `
  -Body '{"auto":"mazda3","km":70100,"fecha":"2026-12-01"}'

# POST mantención (crea id 3)
Invoke-RestMethod -Method Post -Uri "$api/mantenciones" -ContentType "application/json" `
  -Body '{"auto":"explorer","item":"filtro_aire","km":96500,"fecha":"2026-11-20","costo":32000,"taller":"Taller de ejemplo"}'

# PUT
Invoke-RestMethod -Method Put -Uri "$api/mantenciones/3" -ContentType "application/json" `
  -Body '{"auto":"explorer","item":"filtro_habitaculo","km":96500,"fecha":"2026-11-20","costo":28000,"taller":"Otro taller"}'

# PATCH
Invoke-RestMethod -Method Patch -Uri "$api/mantenciones/3" -ContentType "application/json" -Body '{"costo":30000}'

# DELETE
Invoke-RestMethod -Method Delete -Uri "$api/mantenciones/3"
```
Las respuestas son las mismas que en los ejemplos con `curl`.

---

## Seguridad

| Protección | Cómo | Por qué |
|---|---|---|
| Límite de peticiones | 60 por minuto por IP; si se supera responde **429** con `Retry-After`. El conteo vive en la base (tabla `limite_peticiones`), así funciona aunque Vercel levante varias instancias. | La API es pública: evita saturarla o agotar el plan gratuito. |
| Topes de datos | Máximo 300 registros por tabla; textos de máximo 60 caracteres; km hasta 600.000 y saltos de máximo 20.000; costo hasta $5.000.000; cuerpo de máximo 2.000 bytes (413). | Nadie puede llenar la base ni enviar datos absurdos. |
| Validación | Tipos, rangos, categorías, ítem válido para cada auto, fechas no futuras, odómetro que no retrocede y campos extra rechazados, con 400 y mensajes en español. | Solo entran datos coherentes con el problema. |
| Errores sin detalles internos | Los errores inesperados responden 500 con un mensaje genérico; nunca se muestra el traceback de Python ni el error de la base. | No dar pistas a un atacante. |
| Consultas parametrizadas | Todo el SQL usa parámetros (`%s`); los nombres de columna del PATCH solo pueden venir del modelo validado. | Evita inyección SQL. |
| Sin secretos en el código | La conexión se lee de la variable `DATABASE_URL`, configurada como secreto en Vercel. | El repositorio es público. |

---

## Cómo ejecutarla

### Estructura
```
├── api/
│   └── index.py        # toda la API (FastAPI): pautas, validación, rutas
├── requirements.txt    # fastapi, psycopg
├── vercel.json         # dirige todas las rutas a api/index.py
├── .gitignore
└── README.md
```

### Publicar en Vercel (gratis)
1. Crear cuenta en [vercel.com](https://vercel.com) entrando con GitHub.
2. **Add New → Project**, elegir este repositorio y presionar **Deploy**.
3. En el proyecto: **Storage → Create Database → Neon (Postgres)**, plan gratuito, conectarla al proyecto. Esto crea el secreto `DATABASE_URL`.
4. **Deployments → Redeploy**. En la primera visita la API crea las tablas, carga el kilometraje inicial de cada auto y una mantención de ejemplo por auto.

### Correr localmente
```bash
pip install -r requirements.txt uvicorn
export DATABASE_URL="postgresql://usuario:clave@host/base"   # PowerShell: $env:DATABASE_URL="..."
uvicorn api.index:app --reload
```
Abrir http://localhost:8000/
