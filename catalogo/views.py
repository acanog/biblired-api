from django.db import transaction
from django.db.models import Count, F, ProtectedError, Q, Sum
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from .models import Autor, Libro, Prestamo
from .serializers import AutorSerializer, LibroSerializer, PrestamoSerializer


class Conflicto(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La operación entra en conflicto con otros registros."
    default_code = "conflicto"


class EliminacionProtegidaMixin:
    """RN-07: si on_delete=PROTECT impide borrar, responde 409 con un mensaje claro (no 500)."""

    mensaje_eliminacion_protegida = "No se puede eliminar porque tiene registros asociados."

    def perform_destroy(self, instancia):
        try:
            instancia.delete()
        except ProtectedError:
            raise Conflicto(self.mensaje_eliminacion_protegida)


class AutorViewSet(EliminacionProtegidaMixin, viewsets.ModelViewSet):
    # annotate + Count calcula total_libros en la misma consulta del listado.
    # order_by explícito: el ordering del modelo no se aplica a consultas con GROUP BY.
    queryset = Autor.objects.annotate(total_libros=Count("libros")).order_by("nombre")
    serializer_class = AutorSerializer
    search_fields = ["nombre", "nacionalidad"]
    ordering_fields = ["nombre", "creado_en"]
    mensaje_eliminacion_protegida = "No se puede eliminar el autor porque tiene libros registrados."

    @action(detail=True, methods=["get"])
    def libros(self, request, pk=None):
        """Libros de un autor: /api/autores/{id}/libros/"""
        autor = self.get_object()
        libros = autor.libros.select_related("autor")
        pagina = self.paginate_queryset(libros)
        serializer = LibroSerializer(pagina, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)


class LibroViewSet(EliminacionProtegidaMixin, viewsets.ModelViewSet):
    # select_related trae el autor en la misma consulta (evita el problema N+1).
    queryset = Libro.objects.select_related("autor")
    serializer_class = LibroSerializer
    filterset_fields = ["genero", "autor"]
    search_fields = ["titulo", "isbn"]
    ordering_fields = ["titulo", "anio_publicacion"]
    mensaje_eliminacion_protegida = "No se puede eliminar el libro porque tiene préstamos registrados."

    @action(detail=False, methods=["get"])
    def disponibles(self, request):
        """Solo libros con al menos un ejemplar disponible: /api/libros/disponibles/"""
        libros = self.filter_queryset(self.get_queryset().exclude(ejemplares_disponibles=0))
        pagina = self.paginate_queryset(libros)
        serializer = self.get_serializer(pagina, many=True)
        return self.get_paginated_response(serializer.data)


class PrestamoViewSet(viewsets.ModelViewSet):
    # select_related trae el libro y su autor en la misma consulta.
    queryset = Prestamo.objects.select_related("libro", "libro__autor")
    serializer_class = PrestamoSerializer
    # Según el documento, los préstamos no se reemplazan completos (sin PUT).
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_fields = ["estado", "documento_usuario"]
    search_fields = ["nombre_usuario", "documento_usuario", "libro__titulo"]
    ordering_fields = ["fecha_prestamo", "fecha_devolucion_esperada"]

    def perform_destroy(self, prestamo):
        # Si se elimina un préstamo ACTIVO, su ejemplar vuelve al inventario.
        with transaction.atomic():
            activos_borrados, _ = Prestamo.objects.filter(
                pk=prestamo.pk, estado=Prestamo.Estado.ACTIVO
            ).delete()
            if activos_borrados:
                Libro.objects.filter(pk=prestamo.libro_id).update(
                    ejemplares_disponibles=F("ejemplares_disponibles") + 1
                )
            else:
                Prestamo.objects.filter(pk=prestamo.pk).delete()

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        """Registra la devolución: /api/prestamos/{id}/devolver/ (RN-06 y RN-08)."""
        prestamo = self.get_object()
        with transaction.atomic():
            # El filtro por ACTIVO impide devolver dos veces el mismo préstamo (RN-08),
            # incluso si llegan dos peticiones al mismo tiempo.
            devueltos = Prestamo.objects.filter(
                pk=prestamo.pk, estado=Prestamo.Estado.ACTIVO
            ).update(
                estado=Prestamo.Estado.DEVUELTO,
                fecha_devolucion_real=timezone.localdate(),
            )
            if devueltos:
                Libro.objects.filter(pk=prestamo.libro_id).update(
                    ejemplares_disponibles=F("ejemplares_disponibles") + 1
                )
        if not devueltos:
            return Response(
                {"detail": "Este préstamo ya fue devuelto; no se puede devolver de nuevo."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        prestamo.refresh_from_db()
        return Response(self.get_serializer(prestamo).data)


class EstadisticasViewSet(viewsets.ViewSet):
    """Resumen general de la biblioteca: /api/estadisticas/"""

    def list(self, request):
        hoy = timezone.localdate()
        libros = Libro.objects.aggregate(
            total_libros=Count("id"),
            total_ejemplares=Sum("ejemplares_totales"),
        )
        prestamos = Prestamo.objects.aggregate(
            prestamos_activos=Count("id", filter=Q(estado=Prestamo.Estado.ACTIVO)),
            prestamos_vencidos=Count(
                "id",
                filter=Q(estado=Prestamo.Estado.ACTIVO, fecha_devolucion_esperada__lt=hoy),
            ),
        )
        autores = (
            Autor.objects.annotate(total_prestamos=Count("libros__prestamos"))
            .filter(total_prestamos__gt=0)
            .order_by("-total_prestamos", "nombre")[:3]
        )
        return Response(
            {
                "total_libros": libros["total_libros"],
                "total_ejemplares": libros["total_ejemplares"] or 0,
                "prestamos_activos": prestamos["prestamos_activos"],
                "prestamos_vencidos": prestamos["prestamos_vencidos"],
                "autores_mas_prestados": [
                    {
                        "id": autor.id,
                        "nombre": autor.nombre,
                        "total_prestamos": autor.total_prestamos,
                    }
                    for autor in autores
                ],
            }
        )
