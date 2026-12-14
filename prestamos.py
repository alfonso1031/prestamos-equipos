from contextlib import AbstractContextManager
from datetime import date, timedelta
from typing import Protocol

from observabilidad import tracer


class EquipoNoExiste(Exception):
    pass


class SinDisponibilidad(Exception):
    pass


class FalloDemostracion(Exception):
    pass


# I: el catálogo solo necesita lectura. El servicio de préstamos usa otro contrato.
class CatalogoEquipos(Protocol):
    def listar_equipos(self) -> list[dict]: ...


class OperacionesPrestamo(Protocol):
    def bloquear_equipo(self, equipo_id: int) -> dict | None: ...
    def descontar(self, equipo_id: int) -> None: ...
    def registrar(self, usuario_id: int, equipo_id: int, vence: date) -> int: ...


class AlmacenPrestamos(Protocol):
    def transaccion(self) -> AbstractContextManager[OperacionesPrestamo]: ...


class PoliticaPlazo(Protocol):
    def calcular(self, desde: date) -> date: ...


# L: ambas políticas aceptan una fecha y siempre devuelven una fecha posterior.
class PlazoCorto:
    def calcular(self, desde: date) -> date:
        return desde + timedelta(days=1)


class PlazoExtendido:
    def calcular(self, desde: date) -> date:
        return desde + timedelta(days=3)


class ServicioPrestamos:
    # D: el servicio recibe un almacén por contrato, sin importar el adaptador SQL.
    def __init__(self, almacen: AlmacenPrestamos, plazos: dict[str, PoliticaPlazo]):
        self.almacen = almacen
        self.plazos = plazos

    # S: aquí se decide si se presta y cuándo vence. El adaptador ejecuta SQL.
    def prestar(self, usuario_id, equipo_id, simular_fallo=False):
        with tracer.start_as_current_span("prestamo.registrar"):
            with self.almacen.transaccion() as transaccion:
                equipo = transaccion.bloquear_equipo(equipo_id)
                if equipo is None:
                    raise EquipoNoExiste()
                if equipo["disponibles"] == 0:
                    raise SinDisponibilidad()

                # O: una política registrada para otro tipo no cambia este método.
                vence = self.plazos[equipo["tipo"]].calcular(date.today())
                transaccion.descontar(equipo_id)
                if simular_fallo:
                    raise FalloDemostracion()
                prestamo_id = transaccion.registrar(usuario_id, equipo_id, vence)

        return {"id": prestamo_id, "equipo_id": equipo_id, "vence": vence}
