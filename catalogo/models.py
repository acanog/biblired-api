from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from .validators import (
    validar_anio_publicacion,
    validar_documento,
    validar_fecha_no_futura,
    validar_fechas_prestamo,
    validar_isbn,
)


class Autor(models.Model):
    nombre = models.CharField("nombre", max_length=120)
    nacionalidad = models.CharField("nacionalidad", max_length=60, blank=True)
    fecha_nacimiento = models.DateField(
        "fecha de nacimiento",
        null=True,
        blank=True,
        validators=[validar_fecha_no_futura],
    )
    creado_en = models.DateTimeField("creado en", auto_now_add=True)

    class Meta:
        verbose_name = "autor"
        verbose_name_plural = "autores"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Libro(models.Model):
    class Genero(models.TextChoices):
        NOVELA = "NOVELA", "Novela"
        CUENTO = "CUENTO", "Cuento"
        POESIA = "POESIA", "Poesía"
        ENSAYO = "ENSAYO", "Ensayo"
        TECNICO = "TECNICO", "Técnico"
        INFANTIL = "INFANTIL", "Infantil"

    titulo = models.CharField("título", max_length=200)
    isbn = models.CharField(
        "ISBN",
        max_length=13,
        unique=True,
        validators=[validar_isbn],
        error_messages={"unique": "Ya existe un libro con este ISBN."},
    )
    autor = models.ForeignKey(
        Autor,
        on_delete=models.PROTECT,
        related_name="libros",
        verbose_name="autor",
    )
    genero = models.CharField("género", max_length=10, choices=Genero.choices)
    anio_publicacion = models.PositiveIntegerField(
        "año de publicación",
        validators=[validar_anio_publicacion],
    )
    ejemplares_totales = models.PositiveIntegerField(
        "ejemplares totales",
        validators=[MinValueValidator(1, "Debe haber al menos 1 ejemplar.")],
    )
    ejemplares_disponibles = models.PositiveIntegerField(
        "ejemplares disponibles",
        blank=True,
        help_text="Lo calcula el sistema: al crear el libro es igual a los ejemplares totales.",
    )

    class Meta:
        verbose_name = "libro"
        verbose_name_plural = "libros"
        ordering = ["titulo"]
        constraints = [
            # RN-02 también en la base de datos: nunca más disponibles que totales.
            models.CheckConstraint(
                condition=Q(ejemplares_disponibles__lte=F("ejemplares_totales")),
                name="libro_disponibles_lte_totales",
                violation_error_message=(
                    "Los ejemplares disponibles no pueden superar los ejemplares totales."
                ),
            ),
        ]

    def __str__(self):
        return self.titulo

    def save(self, *args, **kwargs):
        # Al crear el libro, todos sus ejemplares están disponibles.
        if self.pk is None:
            self.ejemplares_disponibles = self.ejemplares_totales
        super().save(*args, **kwargs)


class Prestamo(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = "ACTIVO", "Activo"
        DEVUELTO = "DEVUELTO", "Devuelto"

    libro = models.ForeignKey(
        Libro,
        on_delete=models.PROTECT,
        related_name="prestamos",
        verbose_name="libro",
    )
    nombre_usuario = models.CharField("nombre del usuario", max_length=120)
    documento_usuario = models.CharField(
        "documento del usuario",
        max_length=12,
        validators=[validar_documento],
    )
    fecha_prestamo = models.DateField("fecha de préstamo", default=timezone.localdate)
    fecha_devolucion_esperada = models.DateField("fecha de devolución esperada")
    fecha_devolucion_real = models.DateField(
        "fecha de devolución real",
        null=True,
        blank=True,
    )
    estado = models.CharField(
        "estado",
        max_length=8,
        choices=Estado.choices,
        default=Estado.ACTIVO,
    )

    class Meta:
        verbose_name = "préstamo"
        verbose_name_plural = "préstamos"
        ordering = ["-fecha_prestamo", "-id"]

    def __str__(self):
        return f"{self.libro} - {self.nombre_usuario} ({self.get_estado_display()})"

    def clean(self):
        # Validación entre campos (RN-04). La usa el panel de administración.
        if self.fecha_prestamo and self.fecha_devolucion_esperada:
            validar_fechas_prestamo(self.fecha_prestamo, self.fecha_devolucion_esperada)
