"""Lee la configuración de la práctica y genera las claves internas de Docker."""
import os
import secrets
import sys
from pathlib import Path

DIRECTORIO = Path("/run/prestamos")
USUARIOS = ("alison", "alfonso")


def leer(nombre):
    return (DIRECTORIO / nombre).read_text(encoding="utf-8").strip()


def leer_clave_usuario(usuario):
    variable = f"PRESTAMOS_CLAVE_{usuario.upper()}"
    clave = os.getenv(variable)
    if not clave:
        raise RuntimeError(f"Falta {variable} en la configuración de la API.")
    return clave


def crear():
    DIRECTORIO.mkdir(exist_ok=True)
    for nombre in ("mariadb", "mariadb_root", "jwt"):
        try:
            with (DIRECTORIO / nombre).open("x", encoding="utf-8") as archivo:
                archivo.write(secrets.token_urlsafe(32))
        except FileExistsError:
            continue


if __name__ == "__main__":
    if sys.argv[1:] == ["crear"]:
        crear()
    elif sys.argv[1:] == ["mostrar"]:
        for usuario in USUARIOS:
            print(f"{usuario}: {leer_clave_usuario(usuario)}")
    else:
        raise SystemExit("Uso: python configuracion.py crear|mostrar")
