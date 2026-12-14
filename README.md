# Préstamos de equipos de laboratorio

API para consultar equipos y registrar préstamos. Cuando dos personas solicitan la última unidad, solo una puede obtenerla. El sistema usa Python, FastAPI, MariaDB con InnoDB, JWT, OpenTelemetry y Grafana.

## Requisitos funcionales

1. Iniciar sesión con uno de los usuarios de demostración.
2. Consultar el catálogo y la disponibilidad de cada equipo.
3. Solicitar un préstamo estando autenticado. Si hay stock, se guarda el préstamo y se descuenta una unidad en la misma transacción.
4. Consultar los préstamos propios y su fecha de vencimiento.

El proyector usa un plazo de un día y el multímetro, de tres días. El catálogo permite mostrar diferentes políticas de plazo con la misma API.

## Levantar el sistema con Docker

Las contraseñas de `ana` y `luis` están en el `.env` local de la práctica, en `PRESTAMOS_CLAVE_ANA` y `PRESTAMOS_CLAVE_LUIS`. Si partes de otra copia del proyecto, copia `.env.example` a `.env` y asigna una contraseña distinta a cada cuenta. Git ignora el `.env` y Docker lo excluye de la imagen.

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

## Dónde está cada concepto en el código

| Concepto | Archivo y explicación |
|---|---|
| **S. Responsabilidad única** | `prestamos.py` decide si se puede prestar. `repositorio.py` ejecuta SQL. `main.py` convierte el resultado a HTTP. |
| **O. Abierto/cerrado** | `ServicioPrestamos` recibe sus políticas. Una política nueva se registra al construir el servicio en `main.py`. El método `prestar` conserva su flujo. |
| **L. Sustitución de Liskov** | `PlazoCorto` y `PlazoExtendido` aceptan una fecha y devuelven una posterior. El servicio puede utilizar cualquiera con el mismo contrato. |
| **I. Segregación de interfaces** | `CatalogoEquipos` solo expone lectura. `AlmacenPrestamos` ofrece una transacción al servicio que escribe. |
| **D. Inversión de dependencias** | El servicio depende del contrato `AlmacenPrestamos`. `main.py` le entrega `RepositorioMariaDB` como implementación. |
| **ACID** | `prestamos.py` agrupa las dos escrituras. `repositorio.py` encapsula el bloqueo, `COMMIT` y `ROLLBACK`. `esquema.sql` contiene las restricciones. |
| **Autenticación y errores** | `seguridad.py` verifica la contraseña y el JWT. `main.py` convierte los fallos a respuestas HTTP. |
| **Observabilidad** | `observabilidad.py` registra eventos, cuenta préstamos y mide duración. OpenTelemetry exporta las señales al contenedor de Grafana. |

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
