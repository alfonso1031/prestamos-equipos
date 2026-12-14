import json
import logging

from opentelemetry import metrics, trace

tracer = trace.get_tracer(__name__)
medidor = metrics.get_meter(__name__)
operaciones = medidor.create_counter("prestamos_operaciones", description="Intentos de préstamo")
duracion = medidor.create_histogram("prestamos_duracion", unit="s", description="Tiempo del préstamo")
log = logging.getLogger("prestamos")
log.setLevel(logging.INFO)
log.addHandler(logging.StreamHandler())


def id_traza():
    return f"{trace.get_current_span().get_span_context().trace_id:032x}"


def registrar_resultado(equipo_id, resultado, segundos, nivel):
    atributos = {"resultado": resultado}
    operaciones.add(1, atributos)
    duracion.record(segundos, atributos)
    log.log(nivel, json.dumps({
        "evento": "solicitud_prestamo",
        "equipo_id": equipo_id,
        "resultado": resultado,
        "duracion_ms": round(segundos * 1000, 2),
        "trace_id": id_traza(),
    }))
