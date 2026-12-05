from django.db.models import Count
from rest_framework import viewsets

from .models import Autor, Libro, Prestamo
from .serializers import AutorSerializer, LibroSerializer, PrestamoSerializer


class AutorViewSet(viewsets.ModelViewSet):
    # annotate + Count calcula total_libros en la misma consulta del listado.
    # order_by explícito: el ordering del modelo no se aplica a consultas con GROUP BY.
    queryset = Autor.objects.annotate(total_libros=Count("libros")).order_by("nombre")
    serializer_class = AutorSerializer
    search_fields = ["nombre", "nacionalidad"]
    ordering_fields = ["nombre", "creado_en"]


class LibroViewSet(viewsets.ModelViewSet):
    # select_related trae el autor en la misma consulta (evita el problema N+1).
    queryset = Libro.objects.select_related("autor")
    serializer_class = LibroSerializer
    filterset_fields = ["genero", "autor"]
    search_fields = ["titulo", "isbn"]
    ordering_fields = ["titulo", "anio_publicacion"]


class PrestamoViewSet(viewsets.ModelViewSet):
    # select_related trae el libro y su autor en la misma consulta.
    queryset = Prestamo.objects.select_related("libro", "libro__autor")
    serializer_class = PrestamoSerializer
    # Según el documento, los préstamos no se reemplazan completos (sin PUT).
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = ["estado", "documento_usuario"]
    search_fields = ["nombre_usuario", "documento_usuario", "libro__titulo"]
    ordering_fields = ["fecha_prestamo", "fecha_devolucion_esperada"]
