from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework import serializers

from .models import Autor, Libro, Prestamo
from .validators import (
    validar_anio_publicacion,
    validar_documento,
    validar_fecha_no_futura,
    validar_fechas_prestamo,
    validar_isbn,
)

MAX_PRESTAMOS_ACTIVOS = 3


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
        # La regla del documento se valida una sola vez, en validate_documento_usuario.
        extra_kwargs = {"documento_usuario": {"validators": []}}

    def validate_documento_usuario(self, documento):
        aplicar_validador(validar_documento, documento)
        return documento

    def validate_libro(self, libro):
        # Al editar no se cambia el libro: descuadraría el inventario.
        if self.instance is not None and libro.pk != self.instance.libro_id:
            raise serializers.ValidationError(
                "No se puede cambiar el libro de un préstamo; registre un préstamo nuevo."
            )
        return libro

    def validate(self, datos):
        prestamo = self.instance

        # RN-08: un préstamo devuelto ya no se puede editar.
        if prestamo is not None and prestamo.estado == Prestamo.Estado.DEVUELTO:
            raise serializers.ValidationError("Un préstamo devuelto no se puede editar.")

        # RN-04: al editar se combinan las fechas nuevas con las que ya tiene el préstamo.
        fecha_prestamo = datos.get("fecha_prestamo") or (
            prestamo.fecha_prestamo if prestamo else timezone.localdate()
        )
        fecha_esperada = datos.get("fecha_devolucion_esperada") or (
            prestamo.fecha_devolucion_esperada if prestamo else None
        )
        if fecha_esperada is not None:
            try:
                validar_fechas_prestamo(fecha_prestamo, fecha_esperada)
            except DjangoValidationError as error:
                raise serializers.ValidationError(error.message_dict)

        # RN-05: máximo 3 préstamos ACTIVOS por usuario (sin contar el que se edita).
        documento = datos.get("documento_usuario") or prestamo.documento_usuario
        activos = Prestamo.objects.filter(
            Q(documento_usuario=documento) & Q(estado=Prestamo.Estado.ACTIVO)
        )
        if prestamo is not None:
            activos = activos.exclude(pk=prestamo.pk)
        if activos.count() >= MAX_PRESTAMOS_ACTIVOS:
            raise serializers.ValidationError(
                {
                    "documento_usuario": (
                        f"El usuario ya tiene {MAX_PRESTAMOS_ACTIVOS} préstamos activos; "
                        "debe devolver uno antes de pedir otro."
                    )
                }
            )

        # RN-03: solo se presta si hay al menos un ejemplar disponible.
        if prestamo is None and datos["libro"].ejemplares_disponibles < 1:
            raise serializers.ValidationError({"libro": "El libro no tiene ejemplares disponibles."})

        return datos

    def create(self, datos):
        # RN-06: el préstamo y el descuento del ejemplar ocurren juntos o no ocurre ninguno.
        with transaction.atomic():
            # F() resta en la base de datos, no en Python. El filtro > 0 garantiza que
            # dos pedidos simultáneos no se lleven el mismo último ejemplar.
            descontados = Libro.objects.filter(
                pk=datos["libro"].pk, ejemplares_disponibles__gt=0
            ).update(ejemplares_disponibles=F("ejemplares_disponibles") - 1)
            if descontados == 0:
                raise serializers.ValidationError({"libro": "El libro no tiene ejemplares disponibles."})
            return super().create(datos)
