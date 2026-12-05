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
    readonly_fields = ("ejemplares_disponibles",)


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
    readonly_fields = ("estado", "fecha_devolucion_real")
