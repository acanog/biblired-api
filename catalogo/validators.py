"""Validadores reutilizables del catálogo de BiblioRed.

Cada regla vive en un solo lugar: los modelos la usan (y con ellos el panel
de administración) y los serializadores de la API la reutilizan.
"""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils import timezone

ANIO_MINIMO_PUBLICACION = 1450
DIAS_MAXIMOS_PRESTAMO = 15

# [0-9] en lugar de \d: \d también acepta dígitos de otros alfabetos (p. ej. árabes).
# \A y \Z en lugar de ^ y $: $ aceptaría un salto de línea al final.
validar_isbn = RegexValidator(
    regex=r"\A[0-9]{13}\Z",
    message="El ISBN debe tener exactamente 13 dígitos numéricos.",
)

validar_documento = RegexValidator(
    regex=r"\A[0-9]{6,12}\Z",
    message="El documento debe tener entre 6 y 12 dígitos numéricos.",
)


def validar_fecha_no_futura(fecha):
    """La fecha no puede ser posterior a hoy."""
    if fecha and fecha > timezone.localdate():
        raise ValidationError("La fecha no puede ser futura.")


def validar_anio_publicacion(anio):
    """El año de publicación debe estar entre 1450 y el año actual."""
    anio_actual = timezone.localdate().year
    if anio < ANIO_MINIMO_PUBLICACION or anio > anio_actual:
        raise ValidationError(
            f"El año de publicación debe estar entre {ANIO_MINIMO_PUBLICACION} y {anio_actual}."
        )


def validar_fechas_prestamo(fecha_prestamo, fecha_devolucion_esperada):
    """RN-04: la devolución esperada es posterior al préstamo y máximo 15 días después."""
    if fecha_devolucion_esperada <= fecha_prestamo:
        raise ValidationError(
            {"fecha_devolucion_esperada": "Debe ser posterior a la fecha del préstamo."}
        )
    if fecha_devolucion_esperada > fecha_prestamo + timedelta(days=DIAS_MAXIMOS_PRESTAMO):
        raise ValidationError(
            {
                "fecha_devolucion_esperada": (
                    f"Debe ser como máximo {DIAS_MAXIMOS_PRESTAMO} días después "
                    "de la fecha del préstamo."
                )
            }
        )
