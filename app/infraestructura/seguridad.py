from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.infraestructura.configuracion import USUARIOS, leer, leer_clave_usuario
from app.infraestructura.repositorio import conectar

hash_clave = PasswordHash.recommended()
ALGORITMO = "HS256"
CLAVE_JWT = leer("jwt")


def inicializar_usuarios():
    with conectar() as conexion, conexion.cursor() as cursor:
        # Conserva los identificadores que referencian los préstamos existentes.
        cursor.executemany(
            "UPDATE usuarios SET nombre = %s WHERE nombre = %s",
            (("alison", "ana"), ("alfonso", "luis")),
        )
        for usuario in USUARIOS:
            clave = leer_clave_usuario(usuario)
            cursor.execute("SELECT id, clave_hash FROM usuarios WHERE nombre = %s", (usuario,))
            cuenta = cursor.fetchone()
            if cuenta is None:
                cursor.execute(
                    "INSERT INTO usuarios (nombre, clave_hash) VALUES (%s, %s)",
                    (usuario, hash_clave.hash(clave)),
                )
            elif not hash_clave.verify(clave, cuenta["clave_hash"]):
                cursor.execute(
                    "UPDATE usuarios SET clave_hash = %s WHERE id = %s",
                    (hash_clave.hash(clave), cuenta["id"]),
                )
        conexion.commit()


def emitir_token(nombre, clave) -> str | None:
    with conectar() as conexion, conexion.cursor() as cursor:
        cursor.execute("SELECT id, clave_hash FROM usuarios WHERE nombre = %s", (nombre,))
        usuario = cursor.fetchone()
    if usuario is None or not hash_clave.verify(clave, usuario["clave_hash"]):
        return None

    ahora = datetime.now(timezone.utc)
    claims = {"sub": str(usuario["id"]), "iat": ahora, "exp": ahora + timedelta(minutes=45)}
    return jwt.encode(claims, CLAVE_JWT, algorithm=ALGORITMO)


def verificar_token(token: str) -> int | None:
    try:
        datos = jwt.decode(token, CLAVE_JWT, algorithms=[ALGORITMO],
                           options={"require": ["exp", "sub"]})
        return int(datos["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
