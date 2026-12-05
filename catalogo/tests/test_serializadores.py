"""Pruebas de los serializadores: validaciones de campo y de objeto."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework import serializers

from catalogo.models import Autor, Libro, Prestamo
from catalogo.serializers import AutorSerializer, LibroSerializer, PrestamoSerializer


class AutorSerializerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.autor = Autor.objects.create(nombre="Gabriel García Márquez")
        Libro.objects.create(
            titulo="Cien años de soledad",
            isbn="9780307474728",
            autor=cls.autor,
            genero=Libro.Genero.NOVELA,
            anio_publicacion=1967,
            ejemplares_totales=3,
        )

    def test_fecha_de_nacimiento_futura_no_es_valida(self):
        # Arrange
        manana = timezone.localdate() + timedelta(days=1)
        serializer = AutorSerializer(data={"nombre": "Del futuro", "fecha_nacimiento": manana})

        # Act
        es_valido = serializer.is_valid()

        # Assert
        self.assertFalse(es_valido)
        self.assertIn("fecha_nacimiento", serializer.errors)

    def test_fecha_de_nacimiento_vacia_es_valida(self):
        serializer = AutorSerializer(data={"nombre": "Sin fecha", "fecha_nacimiento": None})

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_total_libros_cuenta_los_libros_del_autor(self):
        # Sin annotate (como al crear), el serializador cuenta los libros.
        datos = AutorSerializer(self.autor).data

        self.assertEqual(datos["total_libros"], 1)


class LibroSerializerTests(TestCase):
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

    def datos_validos(self, **cambios):
        datos = {
            "titulo": "Crónica de una muerte anunciada",
            "isbn": "9781400034710",
            "autor": self.autor.pk,
            "genero": "NOVELA",
            "anio_publicacion": 1981,
            "ejemplares_totales": 2,
        }
        datos.update(cambios)
        return datos

    def test_datos_validos_pasan_la_validacion(self):
        serializer = LibroSerializer(data=self.datos_validos())

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_isbn_con_12_digitos_no_es_valido(self):
        # CP-03
        # Arrange
        serializer = LibroSerializer(data=self.datos_validos(isbn="978140003471"))

        # Act
        es_valido = serializer.is_valid()

        # Assert
        self.assertFalse(es_valido)
        self.assertIn("isbn", serializer.errors)

    def test_isbn_con_letras_no_es_valido(self):
        # CP-03
        serializer = LibroSerializer(data=self.datos_validos(isbn="97814000347AB"))

        self.assertFalse(serializer.is_valid())
        self.assertIn("isbn", serializer.errors)

    def test_isbn_repetido_no_es_valido(self):
        # CP-04 / RN-01
        serializer = LibroSerializer(data=self.datos_validos(isbn=self.libro.isbn))

        self.assertFalse(serializer.is_valid())
        self.assertEqual(str(serializer.errors["isbn"][0]), "Ya existe un libro con este ISBN.")

    def test_editar_un_libro_conservando_su_isbn_es_valido(self):
        serializer = LibroSerializer(self.libro, data={"isbn": self.libro.isbn}, partial=True)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_anio_de_publicacion_futuro_no_es_valido(self):
        # CP-05
        serializer = LibroSerializer(
            data=self.datos_validos(anio_publicacion=timezone.localdate().year + 1)
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("anio_publicacion", serializer.errors)

    def test_anio_de_publicacion_menor_a_1450_no_es_valido(self):
        # CP-05
        serializer = LibroSerializer(data=self.datos_validos(anio_publicacion=1449))

        self.assertFalse(serializer.is_valid())
        self.assertIn("anio_publicacion", serializer.errors)

    def test_anio_de_publicacion_igual_al_actual_es_valido(self):
        # Caso límite de CP-05
        serializer = LibroSerializer(
            data=self.datos_validos(anio_publicacion=timezone.localdate().year)
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_ejemplares_totales_en_cero_no_es_valido(self):
        serializer = LibroSerializer(data=self.datos_validos(ejemplares_totales=0))

        self.assertFalse(serializer.is_valid())
        self.assertIn("ejemplares_totales", serializer.errors)

    def test_ejemplares_disponibles_es_de_solo_lectura(self):
        serializer = LibroSerializer(data=self.datos_validos(ejemplares_disponibles=0))

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("ejemplares_disponibles", serializer.validated_data)

    def test_muestra_el_nombre_del_autor(self):
        datos = LibroSerializer(self.libro).data

        self.assertEqual(datos["autor_nombre"], "Gabriel García Márquez")

    def test_no_permite_reducir_totales_por_debajo_de_los_prestados(self):
        # RN-02
        # Arrange: 2 ejemplares prestados
        Libro.objects.filter(pk=self.libro.pk).update(ejemplares_disponibles=1)
        self.libro.refresh_from_db()
        serializer = LibroSerializer(self.libro, data={"ejemplares_totales": 1}, partial=True)

        # Act
        es_valido = serializer.is_valid()

        # Assert
        self.assertFalse(es_valido)
        self.assertIn("ejemplares_totales", serializer.errors)

    def test_aumentar_totales_aumenta_los_disponibles(self):
        # RN-02
        # Arrange: 1 ejemplar prestado
        Libro.objects.filter(pk=self.libro.pk).update(ejemplares_disponibles=2)
        self.libro.refresh_from_db()
        serializer = LibroSerializer(self.libro, data={"ejemplares_totales": 5}, partial=True)
        serializer.is_valid(raise_exception=True)

        # Act
        serializer.save()

        # Assert
        self.libro.refresh_from_db()
        self.assertEqual((self.libro.ejemplares_totales, self.libro.ejemplares_disponibles), (5, 4))

    def test_reduccion_se_rechaza_si_se_presto_un_ejemplar_despues_de_validar(self):
        # RN-02 sin condición de carrera: la actualización condicional con F() protege el dato.
        # Arrange: se valida con 3 disponibles; luego "otro usuario" presta los 3.
        serializer = LibroSerializer(self.libro, data={"ejemplares_totales": 1}, partial=True)
        serializer.is_valid(raise_exception=True)
        Libro.objects.filter(pk=self.libro.pk).update(ejemplares_disponibles=0)

        # Act / Assert
        with self.assertRaises(serializers.ValidationError):
            serializer.save()
        self.libro.refresh_from_db()
        self.assertEqual(self.libro.ejemplares_totales, 3)


class PrestamoSerializerTests(TestCase):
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
        cls.otro_libro = Libro.objects.create(
            titulo="El amor en los tiempos del cólera",
            isbn="9780307389732",
            autor=autor,
            genero=Libro.Genero.NOVELA,
            anio_publicacion=1985,
            ejemplares_totales=5,
        )

    def datos(self, dias_de_plazo=7, **cambios):
        datos = {
            "libro": self.libro.pk,
            "nombre_usuario": "Ana Pérez",
            "documento_usuario": "1020304050",
            "fecha_devolucion_esperada": self.hoy + timedelta(days=dias_de_plazo),
        }
        datos.update(cambios)
        return datos

    def crear_prestamo(self, documento="1020304050", estado=Prestamo.Estado.ACTIVO):
        return Prestamo.objects.create(
            libro=self.otro_libro,
            nombre_usuario="Ana Pérez",
            documento_usuario=documento,
            fecha_devolucion_esperada=self.hoy + timedelta(days=5),
            estado=estado,
        )

    def test_datos_validos_pasan_la_validacion(self):
        serializer = PrestamoSerializer(data=self.datos())

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_devolucion_anterior_al_prestamo_no_es_valida(self):
        # CP-06 / RN-04
        # Arrange
        serializer = PrestamoSerializer(data=self.datos(dias_de_plazo=-1))

        # Act
        es_valido = serializer.is_valid()

        # Assert
        self.assertFalse(es_valido)
        self.assertIn("fecha_devolucion_esperada", serializer.errors)

    def test_devolucion_el_mismo_dia_del_prestamo_no_es_valida(self):
        # Caso límite de RN-04: debe ser POSTERIOR
        serializer = PrestamoSerializer(data=self.datos(dias_de_plazo=0))

        self.assertFalse(serializer.is_valid())
        self.assertIn("fecha_devolucion_esperada", serializer.errors)

    def test_devolucion_a_mas_de_15_dias_no_es_valida(self):
        # CP-06 / RN-04
        serializer = PrestamoSerializer(data=self.datos(dias_de_plazo=16))

        self.assertFalse(serializer.is_valid())
        self.assertIn("fecha_devolucion_esperada", serializer.errors)

    def test_devolucion_a_15_dias_es_valida(self):
        # Caso límite de RN-04
        serializer = PrestamoSerializer(data=self.datos(dias_de_plazo=15))

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_documento_con_letras_no_es_valido(self):
        serializer = PrestamoSerializer(data=self.datos(documento_usuario="10203A4050"))

        self.assertFalse(serializer.is_valid())
        self.assertIn("documento_usuario", serializer.errors)

    def test_documento_con_mas_de_12_digitos_no_es_valido(self):
        serializer = PrestamoSerializer(data=self.datos(documento_usuario="1234567890123"))

        self.assertFalse(serializer.is_valid())
        self.assertIn("documento_usuario", serializer.errors)

    def test_libro_sin_ejemplares_no_es_valido(self):
        # RN-03
        Libro.objects.filter(pk=self.libro.pk).update(ejemplares_disponibles=0)
        serializer = PrestamoSerializer(data=self.datos())

        self.assertFalse(serializer.is_valid())
        self.assertIn("libro", serializer.errors)

    def test_cuarto_prestamo_activo_del_usuario_no_es_valido(self):
        # RN-05
        for _ in range(3):
            self.crear_prestamo()
        serializer = PrestamoSerializer(data=self.datos())

        self.assertFalse(serializer.is_valid())
        self.assertIn("documento_usuario", serializer.errors)

    def test_los_prestamos_devueltos_no_cuentan_para_el_limite(self):
        # RN-05: solo cuentan los ACTIVOS
        self.crear_prestamo()
        self.crear_prestamo()
        self.crear_prestamo(estado=Prestamo.Estado.DEVUELTO)
        serializer = PrestamoSerializer(data=self.datos())

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_estado_es_de_solo_lectura(self):
        serializer = PrestamoSerializer(data=self.datos(estado="DEVUELTO"))

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("estado", serializer.validated_data)

    def test_no_permite_editar_un_prestamo_devuelto(self):
        # RN-08
        prestamo = self.crear_prestamo(estado=Prestamo.Estado.DEVUELTO)
        serializer = PrestamoSerializer(prestamo, data={"nombre_usuario": "Otro"}, partial=True)

        self.assertFalse(serializer.is_valid())
        self.assertIn("non_field_errors", serializer.errors)

    def test_no_permite_cambiar_el_libro_de_un_prestamo(self):
        prestamo = self.crear_prestamo()
        serializer = PrestamoSerializer(prestamo, data={"libro": self.libro.pk}, partial=True)

        self.assertFalse(serializer.is_valid())
        self.assertIn("libro", serializer.errors)

    def test_crear_prestamo_descuenta_un_ejemplar(self):
        # RN-06
        # Arrange
        serializer = PrestamoSerializer(data=self.datos())
        serializer.is_valid(raise_exception=True)

        # Act
        serializer.save()

        # Assert
        self.libro.refresh_from_db()
        self.assertEqual(self.libro.ejemplares_disponibles, 2)

    def test_crear_falla_si_el_ultimo_ejemplar_se_presto_despues_de_validar(self):
        # RN-03 sin condición de carrera: el filtro ejemplares_disponibles > 0 junto con F()
        # Arrange: se valida con ejemplares; luego "otro usuario" se lleva el último.
        serializer = PrestamoSerializer(data=self.datos())
        serializer.is_valid(raise_exception=True)
        Libro.objects.filter(pk=self.libro.pk).update(ejemplares_disponibles=0)

        # Act / Assert
        with self.assertRaises(serializers.ValidationError):
            serializer.save()
        self.assertFalse(Prestamo.objects.filter(libro=self.libro).exists())
