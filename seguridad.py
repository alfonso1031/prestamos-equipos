from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash

from configuracion import USUARIOS, leer, leer_clave_usuario
from observabilidad import tracer
from repositorio import conectar

hash_clave = PasswordHash.recommended()
oauth2 = OAuth2PasswordBearer(tokenUrl="token")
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


def emitir_token(nombre, clave):
    with conectar() as conexion, conexion.cursor() as cursor:
        cursor.execute("SELECT id, clave_hash FROM usuarios WHERE nombre = %s", (nombre,))
        usuario = cursor.fetchone()
    if usuario is None or not hash_clave.verify(clave, usuario["clave_hash"]):
        raise rechazo("Usuario o contraseña incorrectos.")

    ahora = datetime.now(timezone.utc)
    claims = {"sub": str(usuario["id"]), "iat": ahora, "exp": ahora + timedelta(minutes=45)}
    return jwt.encode(claims, CLAVE_JWT, algorithm=ALGORITMO)


def rechazo(detalle):
    return HTTPException(status_code=401, detail=detalle, headers={"WWW-Authenticate": "Bearer"})


def usuario_actual(token: Annotated[str, Depends(oauth2)]) -> int:
    with tracer.start_as_current_span("autenticacion.verificar_token"):
        try:
            datos = jwt.decode(token, CLAVE_JWT, algorithms=[ALGORITMO],
                               options={"require": ["exp", "sub"]})
            return int(datos["sub"])
        except (jwt.InvalidTokenError, ValueError):
            raise rechazo("Token inválido o vencido.") from None
