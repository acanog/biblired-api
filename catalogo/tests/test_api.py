"""Pruebas de la API: endpoints, códigos HTTP y reglas de negocio."""

from datetime import timedelta

from django.db.models import F
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from catalogo.models import Autor, Libro, Prestamo


def crear_libro(autor, titulo, isbn, genero=Libro.Genero.NOVELA, anio=2000, ejemplares=3):
    return Libro.objects.create(
        titulo=titulo,
        isbn=isbn,
        autor=autor,
        genero=genero,
        anio_publicacion=anio,
        ejemplares_totales=ejemplares,
    )


def crear_prestamo(libro, documento="1020304050", dias_de_plazo=7, **extra):
    """Crea un préstamo ACTIVO y descuenta el ejemplar, como lo hace la API."""
    hoy = timezone.localdate()
    datos = {
        "libro": libro,
        "nombre_usuario": "Ana Pérez",
        "documento_usuario": documento,
        "fecha_devolucion_esperada": hoy + timedelta(days=dias_de_plazo),
    }
    datos.update(extra)
    prestamo = Prestamo.objects.create(**datos)
    if prestamo.estado == Prestamo.Estado.ACTIVO:
        Libro.objects.filter(pk=libro.pk).update(ejemplares_disponibles=F("ejemplares_disponibles") - 1)
    return prestamo


class AutorApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.autor = Autor.objects.create(nombre="Gabriel García Márquez", nacionalidad="Colombiana")
        cls.autor_sin_libros = Autor.objects.create(nombre="Autor Sin Libros")
        crear_libro(cls.autor, "Cien años de soledad", "9780307474728")
        crear_libro(cls.autor, "Relato de un náufrago", "9780307387301", genero=Libro.Genero.ENSAYO)

    # ---------- CP-07: CRUD completo de autores ----------
    def test_crear_autor_responde_201(self):
        # Arrange
        datos = {"nombre": "Isabel Allende", "nacionalidad": "Chilena"}

        # Act
        respuesta = self.client.post(reverse("autor-list"), datos, format="json")

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(respuesta.data["nombre"], "Isabel Allende")
        self.assertEqual(respuesta.data["total_libros"], 0)
        self.assertTrue(Autor.objects.filter(nombre="Isabel Allende").exists())

    def test_listar_autores_responde_200(self):
        respuesta = self.client.get(reverse("autor-list"))

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data["count"], 2)
        totales = {a["nombre"]: a["total_libros"] for a in respuesta.data["results"]}
        self.assertEqual(totales["Gabriel García Márquez"], 2)

    def test_consultar_autor_responde_200(self):
        respuesta = self.client.get(reverse("autor-detail", args=[self.autor.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data["nombre"], "Gabriel García Márquez")
        self.assertEqual(respuesta.data["total_libros"], 2)

    def test_actualizar_autor_responde_200(self):
        # Arrange
        datos = {"nombre": "Gabo", "nacionalidad": "Colombiana"}

        # Act
        respuesta = self.client.put(reverse("autor-detail", args=[self.autor.pk]), datos, format="json")

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data["nombre"], "Gabo")
        self.autor.refresh_from_db()
        self.assertEqual(self.autor.nombre, "Gabo")

    def test_eliminar_autor_sin_libros_responde_204(self):
        respuesta = self.client.delete(reverse("autor-detail", args=[self.autor_sin_libros.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Autor.objects.filter(pk=self.autor_sin_libros.pk).exists())

    # ---------- CP-08 / RN-07 ----------
    def test_eliminar_autor_con_libros_responde_409_y_no_lo_borra(self):
        respuesta = self.client.delete(reverse("autor-detail", args=[self.autor.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_409_CONFLICT)
        self.assertIn("libros", respuesta.data["detail"])
        self.assertTrue(Autor.objects.filter(pk=self.autor.pk).exists())

    # ---------- Acción personalizada ----------
    def test_libros_de_un_autor_lista_solo_sus_libros(self):
        respuesta = self.client.get(reverse("autor-libros", args=[self.autor.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        titulos = [libro["titulo"] for libro in respuesta.data["results"]]
        self.assertEqual(titulos, ["Cien años de soledad", "Relato de un náufrago"])

    # ---------- CP-17 ----------
    def test_consultar_autor_inexistente_responde_404(self):
        respuesta = self.client.get(reverse("autor-detail", args=[99999]))

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_listado_se_pagina_de_a_10(self):
        Autor.objects.bulk_create([Autor(nombre=f"Autor {i:02d}") for i in range(12)])

        respuesta = self.client.get(reverse("autor-list"))

        self.assertEqual(respuesta.data["count"], 14)
        self.assertEqual(len(respuesta.data["results"]), 10)
        self.assertIsNotNone(respuesta.data["next"])


class LibroApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.gabo = Autor.objects.create(nombre="Gabriel García Márquez")
        cls.romulo = Autor.objects.create(nombre="Rómulo Gallegos")
        cls.cien_anios = crear_libro(cls.gabo, "Cien años de soledad", "9780307474728", anio=1967)
        cls.dona_barbara = crear_libro(cls.romulo, "Doña Bárbara", "9788437604183", anio=1929)
        cls.agotado = crear_libro(
            cls.gabo, "Relato de un náufrago", "9780307387301",
            genero=Libro.Genero.ENSAYO, anio=1970, ejemplares=1,
        )
        Libro.objects.filter(pk=cls.agotado.pk).update(ejemplares_disponibles=0)

    def datos_libro(self, **cambios):
        datos = {
            "titulo": "El coronel no tiene quien le escriba",
            "isbn": "9780307350442",
            "autor": self.gabo.pk,
            "genero": "NOVELA",
            "anio_publicacion": 1961,
            "ejemplares_totales": 4,
        }
        datos.update(cambios)
        return datos

    def test_crear_libro_responde_201_con_disponibles_iguales_a_totales(self):
        respuesta = self.client.post(reverse("libro-list"), self.datos_libro(), format="json")

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(respuesta.data["ejemplares_disponibles"], 4)
        self.assertEqual(respuesta.data["autor_nombre"], "Gabriel García Márquez")
        self.assertTrue(Libro.objects.filter(isbn="9780307350442").exists())

    def test_crear_libro_con_isbn_repetido_responde_400(self):
        datos = self.datos_libro(isbn=self.cien_anios.isbn)

        respuesta = self.client.post(reverse("libro-list"), datos, format="json")

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("isbn", respuesta.data)
        self.assertEqual(Libro.objects.filter(isbn=self.cien_anios.isbn).count(), 1)

    # ---------- CP-14 ----------
    def test_filtro_por_genero_y_busqueda_por_titulo(self):
        # Arrange
        parametros = {"genero": "NOVELA", "search": "cien"}

        # Act
        respuesta = self.client.get(reverse("libro-list"), parametros)

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        titulos = [libro["titulo"] for libro in respuesta.data["results"]]
        self.assertEqual(titulos, ["Cien años de soledad"])

    def test_filtro_por_genero_excluye_otros_generos(self):
        respuesta = self.client.get(reverse("libro-list"), {"genero": "ENSAYO"})

        titulos = [libro["titulo"] for libro in respuesta.data["results"]]
        self.assertEqual(titulos, ["Relato de un náufrago"])

    def test_orden_por_anio_de_publicacion_descendente(self):
        respuesta = self.client.get(reverse("libro-list"), {"ordering": "-anio_publicacion"})

        anios = [libro["anio_publicacion"] for libro in respuesta.data["results"]]
        self.assertEqual(anios, [1970, 1967, 1929])

    # ---------- CP-15 ----------
    def test_disponibles_no_incluye_libros_sin_ejemplares(self):
        respuesta = self.client.get(reverse("libro-disponibles"))

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        titulos = [libro["titulo"] for libro in respuesta.data["results"]]
        self.assertNotIn("Relato de un náufrago", titulos)
        self.assertEqual(len(titulos), 2)

    # ---------- RN-02 ----------
    def test_reducir_totales_por_debajo_de_prestados_responde_400(self):
        # Arrange: 2 ejemplares prestados de 3
        crear_prestamo(self.cien_anios)
        crear_prestamo(self.cien_anios, documento="2030405060")

        # Act
        respuesta = self.client.patch(
            reverse("libro-detail", args=[self.cien_anios.pk]), {"ejemplares_totales": 1}, format="json"
        )

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ejemplares_totales", respuesta.data)
        self.cien_anios.refresh_from_db()
        self.assertEqual(self.cien_anios.ejemplares_totales, 3)

    def test_aumentar_totales_responde_200_y_ajusta_disponibles(self):
        crear_prestamo(self.cien_anios)  # 1 prestado

        respuesta = self.client.patch(
            reverse("libro-detail", args=[self.cien_anios.pk]), {"ejemplares_totales": 5}, format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data["ejemplares_disponibles"], 4)

    # ---------- RN-07 ----------
    def test_eliminar_libro_con_prestamos_responde_409_y_no_lo_borra(self):
        crear_prestamo(self.cien_anios)

        respuesta = self.client.delete(reverse("libro-detail", args=[self.cien_anios.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(Libro.objects.filter(pk=self.cien_anios.pk).exists())

    def test_eliminar_libro_sin_prestamos_responde_204(self):
        respuesta = self.client.delete(reverse("libro-detail", args=[self.dona_barbara.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Libro.objects.filter(pk=self.dona_barbara.pk).exists())

    # ---------- CP-17 ----------
    def test_consultar_libro_inexistente_responde_404(self):
        respuesta = self.client.get(reverse("libro-detail", args=[99999]))

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_listado_de_libros_no_tiene_consultas_n_mas_1(self):
        # select_related: 1 consulta para contar + 1 consulta con los autores incluidos
        with self.assertNumQueries(2):
            self.client.get(reverse("libro-list"))


class PrestamoApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hoy = timezone.localdate()
        autor = Autor.objects.create(nombre="Gabriel García Márquez")
        cls.libro = crear_libro(autor, "Cien años de soledad", "9780307474728", ejemplares=3)
        cls.otro_libro = crear_libro(autor, "El amor en los tiempos del cólera", "9780307389732", ejemplares=5)
        cls.agotado = crear_libro(autor, "Relato de un náufrago", "9780307387301", ejemplares=1)
        Libro.objects.filter(pk=cls.agotado.pk).update(ejemplares_disponibles=0)

    def datos_prestamo(self, dias_de_plazo=7, **cambios):
        datos = {
            "libro": self.libro.pk,
            "nombre_usuario": "Ana Pérez",
            "documento_usuario": "1020304050",
            "fecha_devolucion_esperada": (self.hoy + timedelta(days=dias_de_plazo)).isoformat(),
        }
        datos.update(cambios)
        return datos

    def disponibles(self, libro):
        libro.refresh_from_db()
        return libro.ejemplares_disponibles

    # ---------- CP-09 / RN-06 ----------
    def test_crear_prestamo_valido_responde_201_y_descuenta_un_ejemplar(self):
        # Arrange
        datos = self.datos_prestamo()

        # Act
        respuesta = self.client.post(reverse("prestamo-list"), datos, format="json")

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(respuesta.data["estado"], "ACTIVO")
        self.assertEqual(respuesta.data["fecha_prestamo"], self.hoy.isoformat())
        self.assertEqual(self.disponibles(self.libro), 2)

    # ---------- CP-10 / RN-03 ----------
    def test_prestamo_de_libro_sin_ejemplares_responde_400_y_no_se_crea(self):
        datos = self.datos_prestamo(libro=self.agotado.pk)

        respuesta = self.client.post(reverse("prestamo-list"), datos, format="json")

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("libro", respuesta.data)
        self.assertFalse(Prestamo.objects.filter(libro=self.agotado).exists())
        self.assertEqual(self.disponibles(self.agotado), 0)

    # ---------- CP-11 / RN-05 ----------
    def test_cuarto_prestamo_activo_del_mismo_usuario_responde_400(self):
        # Arrange
        for _ in range(3):
            crear_prestamo(self.otro_libro, documento="5555555")

        # Act
        respuesta = self.client.post(
            reverse("prestamo-list"), self.datos_prestamo(documento_usuario="5555555"), format="json"
        )

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("documento_usuario", respuesta.data)
        self.assertEqual(Prestamo.objects.filter(documento_usuario="5555555").count(), 3)
        self.assertEqual(self.disponibles(self.libro), 3)

    # ---------- RN-04 ----------
    def test_devolucion_esperada_a_mas_de_15_dias_responde_400(self):
        respuesta = self.client.post(
            reverse("prestamo-list"), self.datos_prestamo(dias_de_plazo=16), format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("fecha_devolucion_esperada", respuesta.data)
        self.assertEqual(self.disponibles(self.libro), 3)

    # ---------- CP-12 / RN-06 ----------
    def test_devolver_prestamo_activo_responde_200_y_repone_el_ejemplar(self):
        # Arrange
        prestamo = crear_prestamo(self.libro)

        # Act
        respuesta = self.client.post(reverse("prestamo-devolver", args=[prestamo.pk]))

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data["estado"], "DEVUELTO")
        self.assertEqual(respuesta.data["fecha_devolucion_real"], self.hoy.isoformat())
        prestamo.refresh_from_db()
        self.assertEqual(prestamo.estado, Prestamo.Estado.DEVUELTO)
        self.assertEqual(self.disponibles(self.libro), 3)

    # ---------- CP-13 / RN-08 ----------
    def test_devolver_prestamo_ya_devuelto_responde_400_sin_cambiar_ejemplares(self):
        # Arrange
        prestamo = crear_prestamo(self.libro)
        self.client.post(reverse("prestamo-devolver", args=[prestamo.pk]))

        # Act
        respuesta = self.client.post(reverse("prestamo-devolver", args=[prestamo.pk]))

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("detail", respuesta.data)
        self.assertEqual(self.disponibles(self.libro), 3)

    def test_editar_prestamo_devuelto_responde_400(self):
        # RN-08
        prestamo = crear_prestamo(self.libro, estado=Prestamo.Estado.DEVUELTO)

        respuesta = self.client.patch(
            reverse("prestamo-detail", args=[prestamo.pk]), {"nombre_usuario": "Otra"}, format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        prestamo.refresh_from_db()
        self.assertEqual(prestamo.nombre_usuario, "Ana Pérez")

    def test_editar_fecha_de_un_prestamo_activo_responde_200(self):
        prestamo = crear_prestamo(self.libro)
        nueva_fecha = self.hoy + timedelta(days=10)

        respuesta = self.client.patch(
            reverse("prestamo-detail", args=[prestamo.pk]),
            {"fecha_devolucion_esperada": nueva_fecha.isoformat()},
            format="json",
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        prestamo.refresh_from_db()
        self.assertEqual(prestamo.fecha_devolucion_esperada, nueva_fecha)

    def test_cambiar_el_libro_de_un_prestamo_responde_400(self):
        prestamo = crear_prestamo(self.libro)

        respuesta = self.client.patch(
            reverse("prestamo-detail", args=[prestamo.pk]), {"libro": self.otro_libro.pk}, format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("libro", respuesta.data)

    def test_eliminar_prestamo_activo_repone_el_ejemplar(self):
        prestamo = crear_prestamo(self.libro)

        respuesta = self.client.delete(reverse("prestamo-detail", args=[prestamo.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Prestamo.objects.filter(pk=prestamo.pk).exists())
        self.assertEqual(self.disponibles(self.libro), 3)

    def test_eliminar_prestamo_devuelto_no_cambia_el_inventario(self):
        prestamo = crear_prestamo(self.libro, estado=Prestamo.Estado.DEVUELTO)

        respuesta = self.client.delete(reverse("prestamo-detail", args=[prestamo.pk]))

        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.disponibles(self.libro), 3)

    def test_reemplazar_prestamo_con_put_no_esta_permitido(self):
        prestamo = crear_prestamo(self.libro)

        respuesta = self.client.put(
            reverse("prestamo-detail", args=[prestamo.pk]), self.datos_prestamo(), format="json"
        )

        self.assertEqual(respuesta.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_filtro_por_estado_y_documento(self):
        crear_prestamo(self.libro, documento="1111111")
        crear_prestamo(self.libro, documento="2222222")
        crear_prestamo(self.otro_libro, documento="1111111", estado=Prestamo.Estado.DEVUELTO)

        respuesta = self.client.get(
            reverse("prestamo-list"), {"estado": "ACTIVO", "documento_usuario": "1111111"}
        )

        self.assertEqual(respuesta.data["count"], 1)
        self.assertEqual(respuesta.data["results"][0]["documento_usuario"], "1111111")
        self.assertEqual(respuesta.data["results"][0]["estado"], "ACTIVO")

    # ---------- CP-17 ----------
    def test_devolver_prestamo_inexistente_responde_404(self):
        respuesta = self.client.post(reverse("prestamo-devolver", args=[99999]))

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_listado_de_prestamos_no_tiene_consultas_n_mas_1(self):
        crear_prestamo(self.libro)
        crear_prestamo(self.otro_libro)

        # select_related: 1 consulta para contar + 1 consulta con libro y autor incluidos
        with self.assertNumQueries(2):
            self.client.get(reverse("prestamo-list"))


class EstadisticasApiTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        gabo = Autor.objects.create(nombre="Gabriel García Márquez")
        romulo = Autor.objects.create(nombre="Rómulo Gallegos")
        isabel = Autor.objects.create(nombre="Isabel Allende")
        Autor.objects.create(nombre="Autor Sin Préstamos")
        cien_anios = crear_libro(gabo, "Cien años de soledad", "9780307474728", ejemplares=4)
        dona_barbara = crear_libro(romulo, "Doña Bárbara", "9788437604183", ejemplares=2)
        casa = crear_libro(isabel, "La casa de los espíritus", "9788401242267", ejemplares=3)
        # 3 préstamos de Gabo (uno devuelto), 2 de Rómulo (uno vencido), 1 de Isabel
        crear_prestamo(cien_anios, documento="1111111")
        crear_prestamo(cien_anios, documento="2222222")
        crear_prestamo(cien_anios, documento="3333333", estado=Prestamo.Estado.DEVUELTO)
        crear_prestamo(dona_barbara, documento="4444444")
        crear_prestamo(
            dona_barbara,
            documento="5555555",
            fecha_prestamo=hoy - timedelta(days=20),
            fecha_devolucion_esperada=hoy - timedelta(days=5),
        )
        crear_prestamo(casa, documento="6666666")

    # ---------- CP-16 ----------
    def test_estadisticas_coinciden_con_los_datos(self):
        # Act
        respuesta = self.client.get(reverse("estadisticas-list"))

        # Assert
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data["total_libros"], 3)
        self.assertEqual(respuesta.data["total_ejemplares"], 9)
        self.assertEqual(respuesta.data["prestamos_activos"], 5)
        self.assertEqual(respuesta.data["prestamos_vencidos"], 1)

    def test_top_3_de_autores_con_mas_prestamos(self):
        respuesta = self.client.get(reverse("estadisticas-list"))

        ranking = [(a["nombre"], a["total_prestamos"]) for a in respuesta.data["autores_mas_prestados"]]
        self.assertEqual(
            ranking,
            [("Gabriel García Márquez", 3), ("Rómulo Gallegos", 2), ("Isabel Allende", 1)],
        )

    def test_estadisticas_sin_libros_ni_prestamos(self):
        # Arrange
        Prestamo.objects.all().delete()
        Libro.objects.all().delete()

        # Act
        respuesta = self.client.get(reverse("estadisticas-list"))

        # Assert
        self.assertEqual(respuesta.data["total_libros"], 0)
        self.assertEqual(respuesta.data["total_ejemplares"], 0)
        self.assertEqual(respuesta.data["prestamos_activos"], 0)
        self.assertEqual(respuesta.data["autores_mas_prestados"], [])
