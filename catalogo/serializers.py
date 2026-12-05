from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F
from rest_framework import serializers

from .models import Autor, Libro, Prestamo
from .validators import (
    validar_anio_publicacion,
    validar_fecha_no_futura,
    validar_isbn,
)


def aplicar_validador(validador, valor):
    """Ejecuta un validador de validators.py y convierte su error al formato de DRF."""
    try:
        validador(valor)
    except DjangoValidationError as error:
        raise serializers.ValidationError(error.messages)


class AutorSerializer(serializers.ModelSerializer):
    total_libros = serializers.SerializerMethodField()

    class Meta:
        model = Autor
        fields = [
            "id",
            "nombre",
            "nacionalidad",
            "fecha_nacimiento",
            "total_libros",
            "creado_en",
        ]
        read_only_fields = ["creado_en"]
        # La regla de la fecha se valida una sola vez, en validate_fecha_nacimiento.
        extra_kwargs = {"fecha_nacimiento": {"validators": []}}

    def get_total_libros(self, autor):
        # En las consultas del ViewSet, total_libros ya viene calculado con
        # annotate(Count). Al crear un autor no viene anotado, así que se cuenta.
        total = getattr(autor, "total_libros", None)
        return total if total is not None else autor.libros.count()

    def validate_fecha_nacimiento(self, fecha):
        aplicar_validador(validar_fecha_no_futura, fecha)
        return fecha


class LibroSerializer(serializers.ModelSerializer):
    autor_nombre = serializers.CharField(source="autor.nombre", read_only=True)

    class Meta:
        model = Libro
        fields = [
            "id",
            "titulo",
            "isbn",
            "autor",
            "autor_nombre",
            "genero",
            "anio_publicacion",
            "ejemplares_totales",
            "ejemplares_disponibles",
        ]
        # Lo calcula el sistema: al crear es igual a ejemplares_totales.
        read_only_fields = ["ejemplares_disponibles"]
        # Estas reglas se validan una sola vez, en los métodos validate_<campo>.
        extra_kwargs = {
            "isbn": {"validators": []},
            "anio_publicacion": {"validators": []},
        }

    def validate_isbn(self, isbn):
        # RN-01: exactamente 13 dígitos numéricos y sin repetirse.
        aplicar_validador(validar_isbn, isbn)
        repetidos = Libro.objects.filter(isbn=isbn)
        if self.instance is not None:
            repetidos = repetidos.exclude(pk=self.instance.pk)
        if repetidos.exists():
            raise serializers.ValidationError("Ya existe un libro con este ISBN.")
        return isbn

    def validate_anio_publicacion(self, anio):
        aplicar_validador(validar_anio_publicacion, anio)
        return anio

    def validate_ejemplares_totales(self, total):
        # RN-02: no se puede bajar el total por debajo de los ejemplares prestados.
        if self.instance is not None:
            prestados = self.instance.ejemplares_totales - self.instance.ejemplares_disponibles
            if total < prestados:
                raise serializers.ValidationError(
                    f"No se puede reducir a {total}: hay {prestados} ejemplares prestados."
                )
        return total

    def update(self, libro, datos):
        nuevo_total = datos.pop("ejemplares_totales", libro.ejemplares_totales)
        diferencia = nuevo_total - libro.ejemplares_totales
        with transaction.atomic():
            if diferencia:
                # RN-02 con F(): los disponibles cambian en la misma cantidad que el total,
                # y solo si no quedan negativos (por si se prestó un ejemplar mientras tanto).
                ajustados = Libro.objects.filter(
                    pk=libro.pk, ejemplares_disponibles__gte=-diferencia
                ).update(
                    ejemplares_totales=nuevo_total,
                    ejemplares_disponibles=F("ejemplares_disponibles") + diferencia,
                )
                if not ajustados:
                    raise serializers.ValidationError(
                        {"ejemplares_totales": "No se puede reducir por debajo de los ejemplares prestados."}
                    )
                libro.refresh_from_db(fields=["ejemplares_totales", "ejemplares_disponibles"])
            # Los demás campos se guardan sin tocar el inventario.
            for campo, valor in datos.items():
                setattr(libro, campo, valor)
            if datos:
                libro.save(update_fields=list(datos))
        return libro


class PrestamoSerializer(serializers.ModelSerializer):
    libro_titulo = serializers.CharField(source="libro.titulo", read_only=True)
    autor_nombre = serializers.CharField(source="libro.autor.nombre", read_only=True)

    class Meta:
        model = Prestamo
        fields = [
            "id",
            "libro",
            "libro_titulo",
            "autor_nombre",
            "nombre_usuario",
            "documento_usuario",
            "fecha_prestamo",
            "fecha_devolucion_esperada",
            "fecha_devolucion_real",
            "estado",
        ]
        # Los cambia el sistema al registrar la devolución.
        read_only_fields = ["fecha_devolucion_real", "estado"]
