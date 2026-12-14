import logging
import os
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Response
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, PositiveInt

from observabilidad import id_traza, registrar_resultado
from prestamos import (
    CatalogoEquipos, EquipoNoExiste, FalloDemostracion, PlazoCorto,
    PlazoExtendido, ServicioPrestamos, SinDisponibilidad,
)
from repositorio import RepositorioMariaDB, conectar
from seguridad import emitir_token, inicializar_usuarios, usuario_actual

repositorio = RepositorioMariaDB()
catalogo: CatalogoEquipos = repositorio
servicio = ServicioPrestamos(repositorio, {"corto": PlazoCorto(), "extendido": PlazoExtendido()})
modo_demo = os.getenv("PRESTAMOS_MODO_DEMO") == "1"
Usuario = Annotated[int, Depends(usuario_actual)]


@asynccontextmanager
async def vida_app(app):
    inicializar_usuarios()
    yield


app = FastAPI(title="Préstamos de equipos", version="1.0", docs_url=None, redoc_url=None,
              lifespan=vida_app)
app.mount("/swagger", StaticFiles(directory="swagger"), name="swagger")


class SolicitudPrestamo(BaseModel):
    equipo_id: PositiveInt


@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse("/docs")


@app.get("/docs", include_in_schema=False)
def documentacion():
    return get_swagger_ui_html(openapi_url=app.openapi_url, title=app.title + " - Swagger UI",
                               swagger_js_url="/swagger/swagger-ui-bundle.js",
                               swagger_css_url="/swagger/swagger-ui.css",
                               swagger_favicon_url="/swagger/favicon-32x32.png")


@app.get("/salud", include_in_schema=False)
def salud():
    with conectar() as conexion:
        conexion.ping(reconnect=False)
    return {"estado": "ok"}


@app.post("/token", tags=["Sesión"])
def iniciar_sesion(formulario: Annotated[OAuth2PasswordRequestForm, Depends()]):
    token = emitir_token(formulario.username, formulario.password)
    return {"access_token": token, "token_type": "bearer"}


@app.get("/equipos", tags=["Equipos"])
def ver_equipos():
    return catalogo.listar_equipos()


@app.get("/prestamos/mios", tags=["Préstamos"])
def ver_mis_prestamos(usuario: Usuario):
    return repositorio.listar_prestamos(usuario)


@app.post("/prestamos", status_code=201, tags=["Préstamos"])
def crear_prestamo(solicitud: SolicitudPrestamo, usuario: Usuario, respuesta: Response,
                   x_demo_fallo: Annotated[str | None, Header(include_in_schema=False)] = None):
    equipo_id = solicitud.equipo_id
    inicio = perf_counter()
    estado, resultado, nivel = 201, "aprobado", logging.INFO
    try:
        datos = servicio.prestar(usuario, equipo_id, modo_demo and x_demo_fallo == "rollback")
    except EquipoNoExiste:
        estado, resultado, nivel = 404, "equipo_inexistente", logging.WARNING
        datos = {"detail": "No existe el equipo solicitado."}
    except SinDisponibilidad:
        estado, resultado, nivel = 409, "sin_disponibilidad", logging.WARNING
        datos = {"detail": "No quedan unidades disponibles."}
    except FalloDemostracion:
        estado, resultado, nivel = 500, "rollback_demo", logging.ERROR
        datos = {"detail": "Fallo de demostración. Se revirtió el préstamo."}
    except Exception:
        logging.getLogger(__name__).exception("Falló la operación de préstamo")
        estado, resultado, nivel = 500, "error_interno", logging.ERROR
        datos = {"detail": "No se pudo registrar el préstamo."}

    registrar_resultado(equipo_id, resultado, perf_counter() - inicio, nivel)
    traza = id_traza()
    if estado != 201:
        return JSONResponse(datos, status_code=estado, headers={"X-Trace-Id": traza})
    respuesta.headers["X-Trace-Id"] = traza
    return datos
