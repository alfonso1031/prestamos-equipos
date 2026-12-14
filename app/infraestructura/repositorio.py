from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

from app.infraestructura.configuracion import leer
from app.infraestructura.observabilidad import tracer


def conectar():
    return pymysql.connect(
        host="db", user="prestamos", password=leer("mariadb"),
        database="prestamos", cursorclass=DictCursor, connect_timeout=4,
        read_timeout=8, write_timeout=8,
    )


class RepositorioMariaDB:
    # D: este adaptador concreto cumple el contrato que utiliza el servicio.
    def listar_equipos(self):
        with conectar() as conexion, conexion.cursor() as cursor:
            cursor.execute("SELECT id, nombre, tipo, disponibles FROM equipos ORDER BY id")
            return cursor.fetchall()

    def listar_prestamos(self, usuario_id):
        with conectar() as conexion, conexion.cursor() as cursor:
            cursor.execute(
                "SELECT id, equipo_id, vence FROM prestamos WHERE usuario_id = %s ORDER BY id",
                (usuario_id,),
            )
            return cursor.fetchall()

    @contextmanager
    def transaccion(self):
        with tracer.start_as_current_span("mariadb.transaccion"), conectar() as conexion:
            conexion.begin()
            try:
                with conexion.cursor() as cursor:
                    yield TransaccionMariaDB(cursor)
                conexion.commit()
            except Exception:
                conexion.rollback()
                raise


class TransaccionMariaDB:
    def bloquear_equipo(self, equipo_id):
        self.cursor.execute(
            "SELECT tipo, disponibles FROM equipos WHERE id = %s FOR UPDATE", (equipo_id,),
        )
        return self.cursor.fetchone()

    def __init__(self, cursor):
        self.cursor = cursor

    def descontar(self, equipo_id):
        self.cursor.execute(
            "UPDATE equipos SET disponibles = disponibles - 1 WHERE id = %s", (equipo_id,),
        )

    def registrar(self, usuario_id, equipo_id, vence):
        self.cursor.execute(
            "INSERT INTO prestamos (usuario_id, equipo_id, vence) VALUES (%s, %s, %s)",
            (usuario_id, equipo_id, vence),
        )
        return self.cursor.lastrowid
