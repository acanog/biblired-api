"""Pruebas de los modelos: __str__, valores por defecto, restricciones y admin."""

from datetime import timedelta

from django.contrib import admin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import RequestFactory, TestCase
from django.utils import timezone

from catalogo.models import Autor, Libro, Prestamo


class AutorModeloTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.autor = Autor.objects.create(nombre="Gabriel García Márquez")

    def test_str_devuelve_el_nombre_del_autor(self):
        # Act
        texto = str(self.autor)

        # Assert
        self.assertEqual(texto, "Gabriel García Márquez")

    def test_creado_en_se_asigna_automaticamente(self):
        # Act
        autor = Autor.objects.create(nombre="Isabel Allende")

        # Assert
        self.assertIsNotNone(autor.creado_en)

    def test_nacionalidad_y_fecha_de_nacimiento_son_opcionales(self):
        # Arrange
        autor = Autor(nombre="Autor sin datos")

        # Act / Assert: no lanza ValidationError
        autor.full_clean()

    def test_fecha_de_nacimiento_futura_no_es_valida(self):
        # Arrange
        autor = Autor(nombre="Del futuro", fecha_nacimiento=timezone.localdate() + timedelta(days=1))

        # Act / Assert
        with self.assertRaises(ValidationError) as contexto:
            autor.full_clean()
        self.assertIn("fecha_nacimiento", contexto.exception.message_dict)


class LibroModeloTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.autor = Autor.objects.create(nombre="Gabriel García Márquez")
        cls.libro = Libro.objects.create(
            titulo="Cien años de soledad",
            isbn="9780307474728",
            autor=cls.autor,
            genero=Libro.Genero.NOVELA,
            anio_publicacion=1967,
            ejemplares_totales=3,
        )

    def nuevo_libro(self, **cambios):
        datos = {
            "titulo": "El otoño del patriarca",
            "isbn": "9780307350435",
            "autor": self.autor,
            "genero": Libro.Genero.NOVELA,
            "anio_publicacion": 1975,
            "ejemplares_totales": 5,
        }
        datos.update(cambios)
        return Libro(**datos)

    def test_crear_libro_iguala_disponibles_a_totales(self):
        # CP-01
        # Arrange
        libro = self.nuevo_libro(ejemplares_totales=5)

        # Act
        libro.save()

        # Assert
        libro.refresh_from_db()
        self.assertEqual(libro.ejemplares_disponibles, libro.ejemplares_totales)

    def test_crear_libro_ignora_los_disponibles_enviados(self):
        # Arrange
        libro = self.nuevo_libro(ejemplares_totales=2, ejemplares_disponibles=0)

        # Act
        libro.save()

        # Assert
        self.assertEqual(libro.ejemplares_disponibles, 2)

    def test_str_devuelve_el_titulo_del_libro(self):
        # CP-02
        self.assertEqual(str(self.libro), "Cien años de soledad")

    def test_base_de_datos_rechaza_disponibles_mayores_que_totales(self):
        # RN-02 en la base de datos
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Libro.objects.filter(pk=self.libro.pk).update(ejemplares_disponibles=4)

    def test_base_de_datos_rechaza_disponibles_negativos(self):
        # RN-02 en la base de datos
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Libro.objects.filter(pk=self.libro.pk).update(ejemplares_disponibles=-1)

    def test_isbn_con_letras_no_es_valido(self):
        # Arrange
        libro = self.nuevo_libro(isbn="97803073504AB", ejemplares_disponibles=5)

        # Act / Assert
        with self.assertRaises(ValidationError) as contexto:
            libro.full_clean()
        self.assertIn("isbn", contexto.exception.message_dict)

    def test_isbn_con_digitos_de_otro_alfabeto_no_es_valido(self):
        # Caso límite: \d aceptaría dígitos árabes; el validador usa [0-9].
        libro = self.nuevo_libro(isbn="٩٧٨٠٣٠٧٣٥٠٤٣٥", ejemplares_disponibles=5)

        with self.assertRaises(ValidationError) as contexto:
            libro.full_clean()
        self.assertIn("isbn", contexto.exception.message_dict)

    def test_anio_menor_a_1450_no_es_valido(self):
        libro = self.nuevo_libro(anio_publicacion=1449, ejemplares_disponibles=5)

        with self.assertRaises(ValidationError) as contexto:
            libro.full_clean()
        self.assertIn("anio_publicacion", contexto.exception.message_dict)

    def test_no_se_puede_eliminar_un_autor_con_libros(self):
        # PROTECT en la relación Libro -> Autor
        with self.assertRaises(ProtectedError):
            self.autor.delete()


class PrestamoModeloTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hoy = timezone.localdate()
        autor = Autor.objects.create(nombre="Gabriel García Márquez")
        cls.libro = Libro.objects.create(
            titulo="Cien años de soledad",
            isbn="9780307474728",
            autor=autor,
            genero=Libro.Genero.NOVELA,
            anio_publicacion=1967,
            ejemplares_totales=3,
        )
        cls.prestamo = Prestamo.objects.create(
            libro=cls.libro,
            nombre_usuario="Ana Pérez",
            documento_usuario="1020304050",
            fecha_devolucion_esperada=cls.hoy + timedelta(days=7),
        )

    def nuevo_prestamo(self, dias_de_plazo=7, **cambios):
        datos = {
            "libro": self.libro,
            "nombre_usuario": "Luis Gómez",
            "documento_usuario": "2030405060",
            "fecha_prestamo": self.hoy,
            "fecha_devolucion_esperada": self.hoy + timedelta(days=dias_de_plazo),
        }
        datos.update(cambios)
        return Prestamo(**datos)

    def test_str_muestra_libro_usuario_y_estado(self):
        # CP-02
        self.assertEqual(str(self.prestamo), "Cien años de soledad - Ana Pérez (Activo)")

    def test_estado_por_defecto_es_activo(self):
        self.assertEqual(self.prestamo.estado, Prestamo.Estado.ACTIVO)

    def test_fecha_de_prestamo_por_defecto_es_hoy(self):
        self.assertEqual(self.prestamo.fecha_prestamo, self.hoy)

    def test_fecha_de_devolucion_real_inicia_vacia(self):
        self.assertIsNone(self.prestamo.fecha_devolucion_real)

    def test_devolucion_esperada_igual_al_prestamo_no_es_valida(self):
        # RN-04 en clean()
        prestamo = self.nuevo_prestamo(dias_de_plazo=0)

        with self.assertRaises(ValidationError) as contexto:
            prestamo.full_clean()
        self.assertIn("fecha_devolucion_esperada", contexto.exception.message_dict)

    def test_devolucion_esperada_a_mas_de_15_dias_no_es_valida(self):
        # RN-04 en clean()
        prestamo = self.nuevo_prestamo(dias_de_plazo=16)

        with self.assertRaises(ValidationError) as contexto:
            prestamo.full_clean()
        self.assertIn("fecha_devolucion_esperada", contexto.exception.message_dict)

    def test_devolucion_esperada_a_15_dias_es_valida(self):
        # Caso límite de RN-04
        prestamo = self.nuevo_prestamo(dias_de_plazo=15)

        prestamo.full_clean()  # no lanza ValidationError

    def test_documento_con_menos_de_6_digitos_no_es_valido(self):
        prestamo = self.nuevo_prestamo(documento_usuario="12345")

        with self.assertRaises(ValidationError) as contexto:
            prestamo.full_clean()
        self.assertIn("documento_usuario", contexto.exception.message_dict)

    def test_no_se_puede_eliminar_un_libro_con_prestamos(self):
        # PROTECT en la relación Prestamo -> Libro
        with self.assertRaises(ProtectedError):
            self.libro.delete()


class AdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = User.objects.create_superuser("admin", "admin@example.com", "clave-de-prueba-123")
        autor = Autor.objects.create(nombre="Gabriel García Márquez")
        cls.libro = Libro.objects.create(
            titulo="Cien años de soledad",
            isbn="9780307474728",
            autor=autor,
            genero=Libro.Genero.NOVELA,
            anio_publicacion=1967,
            ejemplares_totales=3,
        )
        Prestamo.objects.create(
            libro=cls.libro,
            nombre_usuario="Ana Pérez",
            documento_usuario="1020304050",
            fecha_devolucion_esperada=timezone.localdate() + timedelta(days=7),
        )

    def setUp(self):
        self.peticion = RequestFactory().get("/admin/")
        self.peticion.user = self.usuario

    def test_los_tres_modelos_estan_registrados(self):
        for modelo in (Autor, Libro, Prestamo):
            self.assertTrue(admin.site.is_registered(modelo), modelo.__name__)

    def test_listados_del_admin_cargan(self):
        # Arrange
        self.client.force_login(self.usuario)

        # Act / Assert
        for url in ("/admin/catalogo/autor/", "/admin/catalogo/libro/", "/admin/catalogo/prestamo/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_prestamos_son_de_solo_lectura_en_el_admin(self):
        prestamo_admin = admin.site._registry[Prestamo]

        self.assertFalse(prestamo_admin.has_add_permission(self.peticion))
        self.assertFalse(prestamo_admin.has_change_permission(self.peticion))
        self.assertFalse(prestamo_admin.has_delete_permission(self.peticion))

    def test_ejemplares_totales_son_de_solo_lectura_al_editar_un_libro(self):
        campos = admin.site._registry[Libro].get_readonly_fields(self.peticion, self.libro)

        self.assertIn("ejemplares_totales", campos)

    def test_ejemplares_totales_se_pueden_escribir_al_crear_un_libro(self):
        campos = admin.site._registry[Libro].get_readonly_fields(self.peticion, None)

        self.assertNotIn("ejemplares_totales", campos)
        self.assertIn("ejemplares_disponibles", campos)
