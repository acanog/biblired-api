from rest_framework import serializers

from .models import Autor, Libro, Prestamo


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

    def get_total_libros(self, autor):
        # En las consultas del ViewSet, total_libros ya viene calculado con
        # annotate(Count). Al crear un autor no viene anotado, así que se cuenta.
        total = getattr(autor, "total_libros", None)
        return total if total is not None else autor.libros.count()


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
