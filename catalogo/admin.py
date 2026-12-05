from django.contrib import admin

from .models import Autor, Libro, Prestamo

admin.site.site_header = "BiblioRed - Administración"
admin.site.site_title = "BiblioRed"


@admin.register(Autor)
class AutorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "nacionalidad", "fecha_nacimiento", "creado_en")
    search_fields = ("nombre", "nacionalidad")


@admin.register(Libro)
class LibroAdmin(admin.ModelAdmin):
    list_display = (
        "titulo",
        "isbn",
        "autor",
        "genero",
        "anio_publicacion",
        "ejemplares_totales",
        "ejemplares_disponibles",
    )
    list_filter = ("genero",)
    search_fields = ("titulo", "isbn")
    list_select_related = ("autor",)

    def get_readonly_fields(self, request, obj=None):
        # Al editar un libro, el inventario solo cambia por la API, que aplica RN-02.
        if obj is not None:
            return ("ejemplares_totales", "ejemplares_disponibles")
        return ("ejemplares_disponibles",)


@admin.register(Prestamo)
class PrestamoAdmin(admin.ModelAdmin):
    list_display = (
        "libro",
        "nombre_usuario",
        "documento_usuario",
        "fecha_prestamo",
        "fecha_devolucion_esperada",
        "fecha_devolucion_real",
        "estado",
    )
    list_filter = ("estado",)
    search_fields = ("nombre_usuario", "documento_usuario", "libro__titulo")
    list_select_related = ("libro",)

    # Los préstamos se registran y devuelven por la API, que aplica RN-03 a RN-08
    # (descuento de ejemplares, límite por usuario, devolución). Aquí solo se consultan.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
