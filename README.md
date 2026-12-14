# Préstamos de equipos de laboratorio

API para consultar equipos y registrar préstamos. Cuando dos personas solicitan la última unidad, solo una puede obtenerla. El sistema usa Python, FastAPI, MariaDB con InnoDB, JWT, OpenTelemetry y Grafana.

## Requisitos del proyecto

### Requisitos funcionales

| ID | Funcionalidad | Cómo se usa |
|---|---|---|
| RF-01 | Iniciar sesión | `POST /token` valida el usuario y la contraseña y entrega un JWT. |
| RF-02 | Consultar disponibilidad | `GET /equipos` lista los equipos y las unidades disponibles. |
| RF-03 | Solicitar un préstamo | `POST /prestamos` recibe el ID del equipo. Si el usuario tiene una sesión válida y hay stock, devuelve el préstamo registrado y su vencimiento. |
| RF-04 | Consultar los préstamos propios | `GET /prestamos/mios` muestra los préstamos y vencimientos del usuario autenticado. |

### Reglas de negocio

| ID | Regla | Dónde se comprueba |
|---|---|---|
| RN-01 | El catálogo se puede consultar sin iniciar sesión. Crear un préstamo y consultar los préstamos propios requieren una sesión válida. Una sesión ausente o inválida recibe `401`. | [Rutas del catálogo y de préstamos](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L70) · [Verificación del JWT](seguridad.py#L59) |
| RN-02 | El préstamo se asigna al usuario identificado por el JWT. El listado personal se filtra con ese mismo identificador. | [Listado y solicitud](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L75) · [Consulta por usuario](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/repositorio.py#L25) |
| RN-03 | Cada préstamo aprobado corresponde a un equipo y descuenta una unidad. Un equipo inexistente devuelve `404` y un equipo agotado devuelve `409`. | [Validación y descuento](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L59) · [Respuestas HTTP](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L88) |
| RN-04 | El plazo depende del tipo de equipo. El proyector usa un día calendario y el multímetro, tres días calendario, desde la fecha del préstamo. | [Políticas de plazo](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L39) · [Catálogo inicial](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/esquema.sql#L23) |
| RN-05 | El descuento y el registro del préstamo se confirman juntos. Si falla la operación, se revierten los cambios de esa solicitud. El stock nunca puede ser negativo. | [Transacción](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/repositorio.py#L34) · [Restricción de stock](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/esquema.sql#L11) |
| RN-06 | Si dos solicitudes compiten por la última unidad, como máximo se confirma una. Cada préstamo debe referenciar un equipo y un usuario existentes. | [Bloqueo de fila](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/repositorio.py#L47) · [Claves foráneas](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/esquema.sql#L19) |

### Requisitos técnicos del examen

| Requisito | Aplicación en el proyecto |
|---|---|
| **SOLID** | Los cinco principios se explican en [SOLID en el código](#solid-en-el-código). Los comentarios del código marcan dónde se aplican. |
| **ACID** | MariaDB con InnoDB permite demostrar atomicidad, consistencia, aislamiento y durabilidad con los [casos de la defensa](#casos). |
| **Manejo de excepciones** | La API devuelve códigos HTTP según el resultado. La demostración puede provocar un fallo controlado para comprobar el rollback. |
| **Autenticación** | Las contraseñas se verifican mediante hashes Argon2id. Un JWT válido permite acceder a las operaciones protegidas. |
| **Observabilidad** | OpenTelemetry envía logs, métricas y trazas. En Grafana se consultan con Loki, Prometheus y Tempo. |
| **Docker y demostración** | Docker Compose levanta la API, MariaDB y Grafana. Swagger UI y el script de casos permiten demostrar el funcionamiento en vivo. |

## Levantar el sistema con Docker

Las contraseñas de `alison` y `alfonso` están en el `.env` local de la práctica, en `PRESTAMOS_CLAVE_ALISON` y `PRESTAMOS_CLAVE_ALFONSO`. Si partes de otra copia del proyecto, copia `.env.example` a `.env` y asigna una contraseña distinta a cada cuenta. Git ignora el `.env` y Docker lo excluye de la imagen.

Si ya tenías una instalación anterior, renombra `PRESTAMOS_CLAVE_ANA` a `PRESTAMOS_CLAVE_ALISON` y `PRESTAMOS_CLAVE_LUIS` a `PRESTAMOS_CLAVE_ALFONSO`, conservando los valores. Al arrancar, la API cambia los nombres de las cuentas existentes y conserva sus préstamos.

Abre una terminal en esta carpeta y ejecuta el arranque.

```bash
docker compose up --build --wait
docker compose ps -a
```

La primera vez Docker descarga las imágenes y construye la API. Para ensayar sin depender de la descarga durante la defensa, haz la primera construcción con anticipación. La API y MariaDB deben aparecer saludables. El servicio `configurar` termina con código 0 después de generar las claves internas de MariaDB y la clave con la que se firman los JWT. Grafana puede tardar unos segundos adicionales en terminar de arrancar.

- [Swagger UI de la API](http://localhost:8032/docs)
- [Grafana Explore](http://localhost:3032/explore)
- [Estado de la API](http://localhost:8032/salud)

Docker Compose pasa las dos contraseñas a la API. Al arrancar, la API guarda un hash Argon2id en `usuarios.clave_hash`. Si cambias una contraseña en `.env`, ejecuta `docker compose up --wait api` para aplicar el nuevo hash a la misma cuenta y conservar sus préstamos. Puedes iniciar sesión en Swagger UI con cualquiera de las dos cuentas.

La base de datos solo es accesible desde la red interna de Compose y los puertos de la API y de Grafana están ligados a localhost. En la demo local puedes consultar Grafana Explore sin iniciar sesión. La telemetría se guarda en el volumen `telemetria`.

## Casos

```bash
docker compose exec api python demo.py casos
```

Cada ejecución agrega equipos de prueba nuevos para que puedas repetir los casos. El comando usa la API real y consulta MariaDB para comprobar el estado final.

| Caso | Evidencia que debes mostrar |
|---|---|
| Autenticación y acceso | Petición sin token e inválida devuelven `401`. El usuario con sesión obtiene `201`. El segundo usuario solo ve sus propios préstamos. |
| Consistencia | Con el stock en cero, la API responde `409`. Se conserva el stock y la cantidad de préstamos. La tabla de equipos usa una restricción de stock y la de préstamos usa claves foráneas. |
| Excepciones | Un equipo inexistente devuelve `404`. Un fallo controlado devuelve `500` con un mensaje claro y genera un log de error. |
| Atomicidad | El fallo controlado ocurre después de descontar y antes de insertar el préstamo. El `ROLLBACK` deja una unidad disponible y cero préstamos para ese equipo. |
| Aislamiento | Dos usuarios intentan prestar la última unidad. El script mantiene bloqueada la fila al iniciar ambas peticiones. Tras liberarla, una obtiene `201`, la otra `409` y queda un solo préstamo. |
| Durabilidad | Reinicia MariaDB. Conserva el ID que imprimió el caso normal y comprueba que siguen guardados el préstamo confirmado y el stock descontado. |

Para el último caso usa el ID de tu ejecución:

```bash
docker compose restart db
docker compose up --wait
docker compose exec api python demo.py durabilidad ID_DEL_PRESTAMO
```

El fallo intencional se activa desde el script local con una opción de demostración. El flujo ordinario usa la misma transacción sin activar ese fallo.

## Mostrar las tres señales en Grafana

Ejecuta los casos antes de abrir [Explore](http://localhost:3032/explore). Usa los últimos 15 minutos. La exportación de datos es periódica. Si acabas de ejecutar un caso, espera unos segundos y actualiza.

**Logs.** Elige **Loki**, cambia a **Code** y ejecuta:

```logql
{service_name="prestamos-equipos"} | json | evento="solicitud_prestamo"
```

Para ver el rollback solamente, añade `| resultado="rollback_demo"`. El log identifica el equipo, el resultado, la duración y el `trace_id`. Explica qué significan `INFO`, `WARNING` y `ERROR` mirando un préstamo aprobado, uno sin stock y el fallo controlado.

**Métricas.** Elige **Prometheus** y usa una consulta por vez en modo **Code**:

```promql
sum by (resultado) (prestamos_operaciones_total)
```

```promql
1000 * sum by (resultado) (prestamos_duracion_seconds_sum)
     / sum by (resultado) (prestamos_duracion_seconds_count)
```

La primera cuenta las operaciones por resultado y la segunda muestra la duración media en milisegundos desde el inicio de la serie. Mimir se consulta aquí mediante una fuente compatible con Prometheus.

**Trazas.** Copia el ID que imprimió `demo.py`, el encabezado `X-Trace-Id` de Swagger UI o el campo `trace_id` del log. En **Tempo**, usa **TraceID** y ejecuta la consulta con ese valor. Abre `POST /prestamos`, la verificación del token, `prestamo.registrar` y `mariadb.transaccion`. La traza de la última unidad permite hablar sobre el tiempo de espera por el bloqueo. La traza de un fallo permite identificar la transacción que se revirtió.

## SOLID en el código

| Principio | Cómo se aplica aquí | Ir al código |
|---|---|---|
| **S · Responsabilidad única** | El servicio decide si el préstamo procede y calcula el vencimiento. El repositorio ejecuta el SQL. La ruta HTTP recibe la solicitud y devuelve el código de respuesta. | [Servicio](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L56) · [Operaciones SQL](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/repositorio.py#L46) · [Ruta HTTP](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L80) |
| **O · Abierto/cerrado** | El servicio selecciona la política a partir del tipo del equipo. Para agregar un plazo, se implementa y registra otra política. El flujo de `prestar()` sigue igual. | [Selección de política](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L66) · [Registro de políticas](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L24) |
| **L · Sustitución de Liskov** | `PlazoCorto` y `PlazoExtendido` aceptan una fecha y devuelven una fecha posterior. Ambas cumplen lo que el servicio espera de `PoliticaPlazo`, aunque calculen fechas diferentes. | [Contrato de plazo](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L35) · [Dos implementaciones](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L39) |
| **I · Segregación de interfaces** | `CatalogoEquipos` expone solo la consulta que necesita el catálogo. `AlmacenPrestamos` ofrece una transacción con las operaciones de bloqueo, descuento y registro que necesita el préstamo. | [Contratos separados](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L20) · [Uso del catálogo](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L70) |
| **D · Inversión de dependencias** | `ServicioPrestamos` recibe un `AlmacenPrestamos`. En el arranque, `main.py` construye el repositorio de MariaDB y lo entrega al servicio. | [Constructor del servicio](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L50) · [Conexión con MariaDB](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L22) |

Para explicar los demás requisitos, abre la [transacción ACID](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/repositorio.py#L34), la [emisión del JWT](seguridad.py#L43) y su [verificación](seguridad.py#L59), el [manejo de excepciones](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L88) y la [generación de telemetría](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/observabilidad.py#L19).

## Preguntas para la defensa

### 1. Alison bloquea la última unidad y falla justo después de descontarla. Alfonso ya espera por ese equipo. Si su solicitud no agota el tiempo de espera, ¿qué recibe cada uno y cómo queda la base?

**Respuesta.** Alison recibe `500`. El rollback devuelve la unidad y libera el bloqueo. Alfonso adquiere el bloqueo, lee que vuelve a haber una unidad y puede confirmar su préstamo con `201`. El stock final es cero y solo queda el préstamo de Alfonso. La atomicidad revierte el cambio de Alison. El aislamiento hace que Alfonso lea la fila después de que termine la transacción de Alison. [Punto del fallo](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L68) · [Rollback](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/repositorio.py#L34) · [Bloqueo de fila](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/repositorio.py#L47)

### 2. El laboratorio añade equipos de audio con un préstamo de dos días. ¿Cómo los incorporas sin modificar `prestar()` y por qué una política que devuelve la fecha de inicio incumpliría SOLID aunque devuelva un `date`?

**Respuesta.** Se implementa una política que añade dos días, se registra para el tipo `audio` en `main.py` y se usa ese tipo al cargar los equipos. Eso aplica abierto/cerrado porque `prestar()` sigue llamando al mismo contrato. Devolver la fecha de inicio rompe la expectativa de que el vencimiento sea posterior y, por tanto, incumple la sustitución de Liskov. La anotación `date` describe el tipo del valor y el código actual no comprueba por separado que la fecha sea posterior. [Registro de políticas](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/main.py#L24) · [Contrato y políticas](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L35) · [Cálculo de vencimiento](https://github.com/alfonso1031/prestamos-equipos/blob/d340aebad6c74bcbc087792c2524e93219eb49e0/prestamos.py#L66)

## Guion de defensa para 15 minutos

| Minutos | Qué mostrar |
|---|---|
| 0 a 1 | Explica el problema de la última unidad y los cuatro requisitos funcionales. |
| 1 a 3 | Muestra `compose.yaml`, levanta el sistema y verifica los contenedores. |
| 3 a 6 | Abre Swagger UI, demuestra `401`, inicia sesión y muestra un acceso válido. |
| 6 a 10 | Ejecuta los casos, explica el bloqueo y demuestra durabilidad con el reinicio de MariaDB. |
| 10 a 12 | Abre el log, la métrica y la traza en Grafana. |
| 12 a 15 | Explica los comentarios SOLID y enseña dónde ocurre la transacción y cómo se verifica el JWT. |

Para cerrar el entorno ejecuta `docker compose down`. El volumen de MariaDB conserva los préstamos confirmados y las contraseñas de prueba quedan en `.env` entre ensayos. Cuando toque entregar, el aula virtual recibe el enlace al repositorio que contiene este README y los archivos de ejecución.

## Documentación de apoyo

- [Swagger UI y OpenAPI en FastAPI](https://fastapi.tiangolo.com/tutorial/first-steps/)
- [Autenticación con JWT en FastAPI](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- [Transacciones y bloqueo de filas en MariaDB](https://mariadb.com/docs/server/reference/sql-statements/data-manipulation/selecting-data/for-update)
- [Grafana con OpenTelemetry en Docker](https://grafana.com/docs/opentelemetry/docker-lgtm/)
