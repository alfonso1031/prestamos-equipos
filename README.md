# Préstamos de equipos de laboratorio

El programa permite consultar qué equipos del laboratorio están disponibles. Un estudiante inicia sesión, selecciona un equipo y solicita un préstamo. Si hay stock, el sistema guarda el préstamo, calcula su vencimiento y descuenta una unidad. El estudiante puede consultar sus préstamos. Si dos personas solicitan la última unidad a la vez, la base de datos coordina las solicitudes para que solo se confirme un préstamo.

## Tecnologías usadas

| Tecnología | Para qué se usa |
|---|---|
| **Python 3.12, FastAPI y Pydantic** | Implementan la API y validan los datos que recibe. Uvicorn ejecuta el servidor. |
| **Swagger UI** | Permite probar los endpoints de la API desde el navegador. |
| **MariaDB 11.4, InnoDB y PyMySQL** | Guardan los usuarios, equipos y préstamos, y ejecutan las transacciones. |
| **JWT y Argon2id** | PyJWT firma y valida los tokens. Argon2id protege las contraseñas mediante hashes. |
| **OpenTelemetry y Grafana** | OpenTelemetry envía la telemetría. En Grafana se consultan los logs en Loki, las métricas en Prometheus y las trazas en Tempo. |
| **Docker y Docker Compose** | Construyen y levantan los componentes, configuran la red y gestionan los volúmenes. |

## Arquitectura por capas

| Capa | Responsabilidad | Código |
|---|---|---|
| **Presentación** | Recibe las peticiones HTTP, valida los datos, comprueba la sesión y devuelve códigos de respuesta. Aquí se conectan el servicio y sus adaptadores. | [API](./app/presentacion/api.py) |
| **Aplicación** | Contiene el caso de uso del préstamo, las reglas de disponibilidad y las políticas de vencimiento. Trabaja con contratos de repositorio y de transacción. | [Servicio y contratos](./app/aplicacion/prestamos.py) |
| **Infraestructura** | Ejecuta las consultas a MariaDB, administra las credenciales y los JWT, y prepara las señales de observabilidad. | [SQL](./app/infraestructura/repositorio.py) · [Seguridad](./app/infraestructura/seguridad.py) · [Telemetría](./app/infraestructura/observabilidad.py) |

Al ejecutar `POST /prestamos`, la API obtiene el usuario del JWT y llama al servicio. El servicio usa el contrato de transacción para pedir al adaptador que bloquee el equipo, descuente el stock y registre el préstamo. MariaDB confirma o revierte los cambios. La API devuelve el resultado y OpenTelemetry lo relaciona con la solicitud.

```text
app/
  presentacion/api.py                 Rutas HTTP y conexión de las capas
  aplicacion/prestamos.py              Reglas, casos de uso y contratos
  infraestructura/
    configuracion.py                  Variables de entorno y claves internas
    observabilidad.py                 Logs, métricas y trazas
    repositorio.py                    Consultas y transacciones de MariaDB
    seguridad.py                      Hashes de contraseñas y JWT
db/esquema.sql                        Tablas y catálogo inicial
scripts/demo.py                       Casos reproducibles
docs/guia_estudio.pdf                 Guía de estudio
compose.yaml                          Servicios, red y volúmenes
Dockerfile                            Construcción de la API
```

## Requisitos del proyecto

### Requisitos funcionales

| ID | Funcionalidad | Endpoint |
|---|---|---|
| RF-01 | Iniciar sesión y obtener un JWT. | `POST /token` |
| RF-02 | Consultar el catálogo y la disponibilidad de cada equipo. | `GET /equipos` |
| RF-03 | Solicitar un préstamo y recibir su fecha de vencimiento. | `POST /prestamos` |
| RF-04 | Consultar los préstamos propios y sus vencimientos. | `GET /prestamos/mios` |

### Reglas de negocio

| ID | Regla | Dónde se comprueba |
|---|---|---|
| RN-01 | El catálogo se puede consultar sin iniciar sesión. Crear un préstamo y consultar los préstamos propios requiere una sesión válida. Una sesión ausente o inválida recibe `401`. | [Rutas de equipos](./app/presentacion/api.py#L87) · [Sesión](./app/presentacion/api.py#L33) |
| RN-02 | El préstamo se asigna al usuario identificado por el JWT. El listado personal se filtra con el mismo identificador. | [Listado y solicitud](./app/presentacion/api.py#L92) · [Consulta por usuario](./app/infraestructura/repositorio.py#L25) |
| RN-03 | Cada préstamo aprobado descuenta una unidad de un equipo. Si el equipo no existe se devuelve `404`. Si está agotado se devuelve `409`. | [Validación y descuento](./app/aplicacion/prestamos.py#L55) · [Respuestas HTTP](./app/presentacion/api.py#L106) |
| RN-04 | El plazo depende del tipo de equipo. El proyector usa un día calendario y el multímetro, tres días calendario desde la fecha del préstamo. | [Políticas de plazo](./app/aplicacion/prestamos.py#L38) · [Catálogo inicial](./db/esquema.sql#L23) |
| RN-05 | El descuento y el registro del préstamo se confirman juntos. Si falla la operación, se revierten sus cambios. El stock debe mantenerse en cero o más. | [Transacción](./app/infraestructura/repositorio.py#L34) · [Restricción de stock](./db/esquema.sql#L11) |
| RN-06 | Si dos solicitudes compiten por la última unidad, se confirma como máximo una. Cada préstamo referencia un equipo y un usuario existentes. | [Bloqueo de fila](./app/infraestructura/repositorio.py#L47) · [Claves foráneas](./db/esquema.sql#L19) |

### Requisitos técnicos del examen

| Requisito | Cómo se demuestra |
|---|---|
| **SOLID** | Los cinco principios se pueden ubicar en los comentarios y enlaces de [SOLID en el código](#solid-en-el-código). |
| **ACID** | El caso normal, el fallo controlado, las solicitudes concurrentes y el reinicio de MariaDB permiten comprobar las cuatro propiedades. |
| **Manejo de excepciones** | La API devuelve respuestas distintas para una sesión inválida, un equipo inexistente, falta de stock y un fallo interno. |
| **Autenticación** | Las rutas de préstamos validan el JWT y aplican el filtro por usuario. |
| **Observabilidad** | En Grafana se revisan los logs, métricas y trazas generados por los casos del script. |
| **Docker y demostración** | Compose levanta el sistema completo. La API se puede probar en Swagger UI y desde el script de casos. |

## Volúmenes de Docker

| Volumen | Ruta en el contenedor | Qué conserva |
|---|---|---|
| `prestamos-equipos_datos` | `/var/lib/mysql` en MariaDB | El catálogo, el stock, los préstamos y los hashes de las contraseñas. |
| `prestamos-equipos_secretos` | `/run/prestamos` | Las claves internas de MariaDB y la clave de firma de los JWT, generadas por el servicio `configurar`. |
| `prestamos-equipos_telemetria` | `/data` en Grafana LGTM | Los datos de observabilidad. Loki guarda los logs bajo `/data/loki` y Tempo guarda las trazas bajo `/data/tempo`. |

Las contraseñas de demostración se configuran en el `.env` local. Compose se las pasa a la API y MariaDB guarda sus hashes.

## Cómo funcionan Grafana, Loki y Tempo

La API genera eventos, métricas y trazas de las operaciones. OpenTelemetry recoge esas señales y las envía al colector que funciona dentro del contenedor `grafana`.

| Componente | Función en la práctica |
|---|---|
| **Grafana** | Proporciona la pantalla **Explore** para consultar las tres señales. |
| **Loki** | Recibe y guarda los logs. En cada registro del préstamo se puede consultar el equipo, el resultado, la duración y el identificador de la traza. |
| **Prometheus** | Guarda las métricas y permite consultar, por ejemplo, cuántas operaciones hubo y cuánto tardaron. |
| **Tempo** | Recibe y guarda las trazas. Una traza muestra los pasos y la duración de una solicitud. |

En esta configuración, Loki, Prometheus y Tempo funcionan junto con Grafana en la imagen `grafana/otel-lgtm`. Los logs de Loki se guardan bajo `/data/loki` y las trazas de Tempo en `/data/tempo`, incluidos los bloques en `/data/tempo/blocks` y el registro temporal en `/data/tempo/wal`. La ruta `/data` está dentro del volumen de Docker `prestamos-equipos_telemetria`, que conserva estos datos al reiniciar o recrear el contenedor.

Para ver las señales se usa Grafana. Después de abrir un enlace, pulsa **Run query** si la vista no muestra resultados.

- [Abrir logs en Loki](http://localhost:3032/goto/aNK-AjzdR?orgId=1).
- [Abrir métricas en Prometheus](http://localhost:3032/goto/g5o-0CkdR?orgId=1).
- [Abrir trazas en Tempo](http://localhost:3032/goto/3c--0jkOR?orgId=1).

Los enlaces directos fueron creados en la instancia local de esta práctica. En otra instalación, abre [Grafana Explore](http://localhost:3032/explore) y sigue las consultas del paso 6.

## Paso a paso

### 1. Preparar el proyecto

Con Docker Desktop en marcha, abre PowerShell. Si ya tienes la carpeta del proyecto, abre la terminal allí y empieza con el comando que prepara el `.env`.

```powershell
git clone https://github.com/alfonso1031/prestamos-equipos.git
Set-Location prestamos-equipos
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item .env.example .env }
notepad .env
```

Completa `PRESTAMOS_CLAVE_ALISON` y `PRESTAMOS_CLAVE_ALFONSO` con las contraseñas locales de `alison` y `alfonso`. En una instalación anterior que todavía use `PRESTAMOS_CLAVE_ANA` y `PRESTAMOS_CLAVE_LUIS`, renombra esas variables a las nuevas y conserva sus valores. Al arrancar, la API conservará los préstamos de las cuentas al cambiarles el nombre.

### 2. Levantar y comprobar los servicios

```powershell
docker compose config --quiet
docker compose up --build --wait
docker compose ps -a
docker volume ls --filter "label=com.docker.compose.project=prestamos-equipos"
Invoke-RestMethod http://localhost:8032/salud
```

La primera construcción descarga las imágenes y dependencias. La API y MariaDB deben estar saludables. `configurar` termina con código cero cuando prepara las claves internas. La comprobación HTTP devuelve `{"estado":"ok"}`.

### 3. Probar un préstamo en Swagger UI

1. Abre [Swagger UI](http://localhost:8032/docs). Ejecuta `GET /equipos` y copia el ID de un equipo que tenga stock.
2. Abre `POST /prestamos`, pulsa **Try it out** y envía el ID antes de autenticarte. Debe responder `401`.
3. Pulsa **Authorize** e inicia sesión con `alison` o `alfonso`. Usa la contraseña del `.env` y deja vacíos los campos de cliente.
4. Ejecuta de nuevo `POST /prestamos`. Con un equipo disponible debe devolver `201`, el ID del préstamo y su vencimiento. Comprueba el registro en `GET /prestamos/mios`.

### 4. Ejecutar los casos del examen

```powershell
docker compose exec api python demo.py casos
```

El script crea equipos de prueba para cada ejecución. Muestra el acceso con y sin sesión, el préstamo aprobado, el stock agotado, el equipo inexistente, el rollback y la concurrencia por la última unidad. Copia el ID del préstamo normal y uno de los identificadores de traza que imprime.

### 5. Comprobar la durabilidad

Usa el ID del préstamo normal del paso anterior.

```powershell
$prestamoId = Read-Host 'ID del préstamo normal'
docker compose restart db
docker compose up --wait
docker compose exec api python demo.py durabilidad $prestamoId
```

El script comprueba que el préstamo y el descuento de stock siguen registrados después del reinicio.

### 6. Consultar logs, métricas y trazas

Puedes revisar la salida de la API desde la terminal.

```powershell
docker compose logs --tail 30 api
```

Abre [Grafana Explore](http://localhost:3032/explore) y selecciona **Last 15 minutes**. Si acabas de ejecutar los casos, espera unos segundos para que lleguen las señales.

En **Loki**, elige **Code** y ejecuta la consulta. Cada log tiene el equipo, el resultado, la duración y el `trace_id`.

```logql
{service_name="prestamos-equipos"} | json | evento="solicitud_prestamo"
```

En **Prometheus**, elige **Code** y ejecuta una consulta a la vez. La primera cuenta operaciones por resultado y la segunda muestra la duración media en milisegundos.

```promql
sum by (resultado) (prestamos_operaciones_total)
```

```promql
1000 * sum by (resultado) (prestamos_duracion_seconds_sum)
     / sum by (resultado) (prestamos_duracion_seconds_count)
```

En **Tempo**, selecciona **TraceID** y pega un ID del script, de Loki o del encabezado `X-Trace-Id` en Swagger UI. La traza muestra la petición HTTP, la validación del token, el registro del préstamo y la transacción en MariaDB.

### 7. Detener el entorno

```powershell
docker compose down
```

Docker conserva los volúmenes para el siguiente arranque.

## SOLID en el código

| Principio | Cómo se aplica | Código |
|---|---|---|
| **S · Responsabilidad única** | El servicio decide si procede el préstamo. El repositorio ejecuta el SQL y la API traduce el resultado a HTTP. | [Servicio](./app/aplicacion/prestamos.py#L54) · [SQL](./app/infraestructura/repositorio.py#L46) · [Ruta HTTP](./app/presentacion/api.py#L97) |
| **O · Abierto/cerrado** | Se puede agregar una política de plazo y registrarla para otro tipo de equipo sin cambiar el flujo de `prestar()`. | [Selección de política](./app/aplicacion/prestamos.py#L63) · [Registro de políticas](./app/presentacion/api.py#L24) |
| **L · Sustitución de Liskov** | Las dos políticas de plazo reciben una fecha y devuelven una posterior. El servicio puede usar cualquiera bajo el mismo contrato. | [Contrato](./app/aplicacion/prestamos.py#L33) · [Políticas](./app/aplicacion/prestamos.py#L38) |
| **I · Segregación de interfaces** | El catálogo usa una interfaz de lectura. El préstamo usa un contrato separado con las operaciones de la transacción. | [Contratos](./app/aplicacion/prestamos.py#L18) · [Consumo del catálogo](./app/presentacion/api.py#L87) |
| **D · Inversión de dependencias** | El servicio recibe el contrato `AlmacenPrestamos`. La capa de presentación crea el adaptador de MariaDB y lo pasa al servicio. | [Constructor](./app/aplicacion/prestamos.py#L49) · [Conexión de las capas](./app/presentacion/api.py#L22) |

## Preguntas para la defensa

1. Alison bloquea la última unidad y la operación falla justo después de descontarla. Alfonso ya espera por ese equipo. Si su solicitud no agota el tiempo de espera, ¿qué recibe cada uno y cómo queda la base?
2. El laboratorio incorpora equipos de audio con un plazo de dos días. ¿Cómo los agregarías sin modificar `prestar()`? ¿Qué principio se incumpliría si la nueva política devolviera la fecha de inicio aunque siguiera devolviendo un `date`?
