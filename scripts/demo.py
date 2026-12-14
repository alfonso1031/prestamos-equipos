"""Ejecuta los escenarios del examen desde el contenedor de la API."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from time import sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.infraestructura.configuracion import leer_clave_usuario
from app.infraestructura.repositorio import conectar

API = "http://localhost:8000"


def consultar(ruta, metodo="GET", datos=None, token=None, fallo=False):
    cabeceras = {}
    cuerpo = None
    if datos is not None:
        if ruta == "/token":
            cuerpo = urlencode(datos).encode()
            cabeceras["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            cuerpo = json.dumps(datos).encode()
            cabeceras["Content-Type"] = "application/json"
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    if fallo:
        cabeceras["X-Demo-Fallo"] = "rollback"

    solicitud = Request(API + ruta, data=cuerpo, headers=cabeceras, method=metodo)
    try:
        respuesta = urlopen(solicitud, timeout=15)
    except HTTPError as error:
        respuesta = error
    with respuesta:
        return respuesta.status, json.load(respuesta), respuesta.headers.get("X-Trace-Id")


def verificar(condicion, mensaje):
    if not condicion:
        raise SystemExit("FALLÓ: " + mensaje)


def entrar(usuario):
    estado, datos, _ = consultar(
        "/token", "POST", {"username": usuario, "password": leer_clave_usuario(usuario)},
    )
    verificar(estado == 200, f"iniciar sesión como {usuario}")
    return datos["access_token"]


def equipo_de_prueba(nombre, unidades, tipo="corto"):
    with conectar() as conexion, conexion.cursor() as cursor:
        cursor.execute("INSERT INTO equipos (nombre, tipo, disponibles) VALUES (%s, %s, %s)",
                       (f"Demo {nombre}", tipo, unidades))
        identificador = cursor.lastrowid
        conexion.commit()
        return identificador


def estado_equipo(equipo_id):
    with conectar() as conexion, conexion.cursor() as cursor:
        cursor.execute("SELECT disponibles FROM equipos WHERE id = %s", (equipo_id,))
        disponibles = cursor.fetchone()["disponibles"]
        cursor.execute("SELECT COUNT(*) AS total FROM prestamos WHERE equipo_id = %s", (equipo_id,))
        return disponibles, cursor.fetchone()["total"]


def prestar(equipo_id, token=None, fallo=False):
    return consultar("/prestamos", "POST", {"equipo_id": equipo_id}, token, fallo)


def ultima_unidad(equipo_id, tokens):
    barrera = Barrier(3)

    def solicitar(token):
        barrera.wait(timeout=5)
        return prestar(equipo_id, token)

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        with conectar() as bloqueo, bloqueo.cursor() as cursor:
            bloqueo.begin()
            cursor.execute("SELECT id FROM equipos WHERE id = %s FOR UPDATE", (equipo_id,))
            cursor.fetchone()
            futuros = [ejecutor.submit(solicitar, token) for token in tokens]
            barrera.wait(timeout=5)
            # Liberar la fila cuando los dos intentos se hayan iniciado.
            sleep(0.8)
            verificar(all(not futuro.done() for futuro in futuros),
                      "ambos intentos esperan mientras está bloqueada la fila")
            bloqueo.commit()
        return [futuro.result() for futuro in futuros]


def casos():
    equipo = equipo_de_prueba("préstamo normal", 1)
    verificar(prestar(equipo)[0] == 401, "una petición sin token debe devolver 401")
    token_alison = entrar("alison")
    token_alfonso = entrar("alfonso")
    verificar(prestar(equipo, "token-invalido")[0] == 401, "un token inválido debe devolver 401")
    estado, prestamo, traza = prestar(equipo, token_alison)
    verificar(estado == 201 and estado_equipo(equipo) == (0, 1), "guardar y descontar en el caso normal")
    verificar(prestamo["vence"] == str(date.today() + timedelta(days=1)), "aplicar plazo de un día")
    verificar(traza and int(traza, 16) != 0, "la solicitud debe producir una traza")
    estado, lista, _ = consultar("/prestamos/mios", token=token_alfonso)
    verificar(estado == 200 and prestamo["id"] not in [p["id"] for p in lista],
              "cada usuario solo ve sus préstamos")
    print("OK autenticación y préstamo: 401 sin token, 401 token inválido, 201 con sesión.")
    print(f"   Préstamo {prestamo['id']} guardado, stock 0 y traza {traza}.")

    estado, _, _ = prestar(equipo, token_alison)
    verificar(estado == 409 and estado_equipo(equipo) == (0, 1), "no prestar con stock 0")
    verificar(prestar(2147483647, token_alison)[0] == 404, "devolver 404 para un equipo inexistente")
    print("OK consistencia y excepciones: 409 sin stock y 404 para equipo inexistente.")

    equipo = equipo_de_prueba("rollback", 1)
    estado, _, traza_error = prestar(equipo, token_alison, fallo=True)
    verificar(estado == 500 and estado_equipo(equipo) == (1, 0),
              "el fallo posterior al descuento debe restaurar stock y dejar cero préstamos")
    print(f"OK atomicidad: 500, stock restaurado a 1, cero préstamos. Traza {traza_error}.")

    equipo = equipo_de_prueba("última unidad", 1, tipo="extendido")
    resultados = ultima_unidad(equipo, (token_alison, token_alfonso))
    verificar(sorted(r[0] for r in resultados) == [201, 409] and estado_equipo(equipo) == (0, 1),
              "solo un préstamo concurrente puede usar la última unidad")
    aprobado = next(datos for estado, datos, _ in resultados if estado == 201)
    verificar(aprobado["vence"] == str(date.today() + timedelta(days=3)), "aplicar plazo de tres días")
    print("OK aislamiento: 201 y 409, stock 0 y exactamente un préstamo.")
    print(f"Para durabilidad, reinicia db y comprueba el préstamo {prestamo['id']} con:")
    print(f"docker compose exec api python demo.py durabilidad {prestamo['id']}")


def durabilidad(prestamo_id):
    token = entrar("alison")
    estado, lista, _ = consultar("/prestamos/mios", token=token)
    prestamo = next((p for p in lista if p["id"] == prestamo_id), None)
    verificar(estado == 200 and prestamo is not None, "el préstamo confirmado sigue registrado")
    verificar(estado_equipo(prestamo["equipo_id"]) == (0, 1), "el stock descontado sigue almacenado")
    print(f"OK durabilidad: el préstamo {prestamo_id} y el stock 0 siguen en MariaDB.")


if __name__ == "__main__":
    if sys.argv[1:] == ["casos"]:
        casos()
    elif len(sys.argv) == 3 and sys.argv[1] == "durabilidad":
        durabilidad(int(sys.argv[2]))
    else:
        raise SystemExit("Uso: python demo.py casos | python demo.py durabilidad ID")
