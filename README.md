# biblired-api

API REST de **BiblioRed**, el sistema de préstamos de una biblioteca comunitaria. Administra **autores**, **libros** y **préstamos**, y hace cumplir las reglas de negocio del inventario: no prestar libros sin ejemplares, saber quién tiene cada ejemplar y hasta cuándo, y conocer los autores más leídos.

La API está pensada para que más adelante la consuma una aplicación web.

## Tecnologías

| Tecnología | Versión usada | Uso |
|---|---|---|
| Python | 3.11 o superior | Lenguaje base |
| Django | 5.2.20 | Framework web y ORM |
| Django REST Framework | 3.18.3 | Construcción de la API |
| django-filter | 26.2 | Filtros por parámetros de consulta |
| SQLite | La que trae Python | Base de datos |
| coverage | 7.18.0 | Medición de cobertura de pruebas |

## Instalación y ejecución

```bash
git clone https://github.com/acanog/biblired-api.git
cd biblired-api

python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

La API queda en http://127.0.0.1:8000/api/ y se puede navegar desde el navegador (Browsable API de DRF). La raíz del sitio redirige a `/api/`.

Para entrar al panel de administración (http://127.0.0.1:8000/admin/), crea primero un usuario:

```bash
python manage.py createsuperuser
```

## Estructura

```
biblired-api/
├── biblired/          # configuración del proyecto (settings, urls)
├── catalogo/          # aplicación principal
│   ├── migrations/
│   ├── admin.py       # registro en el panel de administración
│   ├── models.py      # Autor, Libro, Prestamo
│   ├── serializers.py # validaciones de la API y reglas de negocio
│   ├── urls.py        # rutas con DefaultRouter
│   ├── validators.py  # reglas reutilizables por modelos y serializadores
│   └── views.py       # ViewSets, acciones personalizadas y estadísticas
├── docs/
│   └── BiblioRed.postman_collection.json  # colección de Postman
├── manage.py
└── requirements.txt
```

## Endpoints

Todas las rutas van bajo `/api/`. Los listados están paginados de a 10 registros (`?page=2`).

| Método | Ruta | Descripción |
|---|---|---|
| GET / POST | `/api/autores/` | Listar y crear autores |
| GET / PUT / PATCH / DELETE | `/api/autores/{id}/` | Consultar, actualizar y eliminar un autor (RN-07) |
| GET | `/api/autores/{id}/libros/` | Libros de un autor |
| GET / POST | `/api/libros/` | Listar y crear libros |
| GET / PUT / PATCH / DELETE | `/api/libros/{id}/` | Consultar, actualizar y eliminar un libro (RN-02, RN-07) |
| GET | `/api/libros/disponibles/` | Solo libros con ejemplares disponibles |
| GET / POST | `/api/prestamos/` | Listar y crear préstamos (RN-03 a RN-06) |
| GET / PATCH / DELETE | `/api/prestamos/{id}/` | Consultar, editar y eliminar un préstamo (RN-08) |
| POST | `/api/prestamos/{id}/devolver/` | Registrar la devolución de un préstamo |
| GET | `/api/estadisticas/` | Resumen general de la biblioteca |

### Filtros, búsqueda y orden

| Recurso | Filtros | Búsqueda (`?search=`) | Orden (`?ordering=`) |
|---|---|---|---|
| Autores | — | nombre, nacionalidad | nombre, creado_en |
| Libros | `genero`, `autor` | titulo, isbn | titulo, anio_publicacion |
| Préstamos | `estado`, `documento_usuario` | nombre del usuario, documento, título | fecha_prestamo, fecha_devolucion_esperada |

Ejemplo: `GET /api/libros/?genero=NOVELA&search=cien&ordering=-anio_publicacion`

### Ejemplos

**Crear un libro** — `POST /api/libros/`

```json
{
  "titulo": "Cien años de soledad",
  "isbn": "9780307474728",
  "autor": 1,
  "genero": "NOVELA",
  "anio_publicacion": 1967,
  "ejemplares_totales": 3
}
```

Respuesta `201 Created`:

```json
{
  "id": 1,
  "titulo": "Cien años de soledad",
  "isbn": "9780307474728",
  "autor": 1,
  "autor_nombre": "Gabriel García Márquez",
  "genero": "NOVELA",
  "anio_publicacion": 1967,
  "ejemplares_totales": 3,
  "ejemplares_disponibles": 3
}
```

**Crear un préstamo** — `POST /api/prestamos/`

```json
{
  "libro": 1,
  "nombre_usuario": "Ana Pérez",
  "documento_usuario": "1020304050",
  "fecha_devolucion_esperada": "2026-12-15"
}
```

Respuesta `201 Created` (el libro queda con un ejemplar disponible menos):

```json
{
  "id": 1,
  "libro": 1,
  "libro_titulo": "Cien años de soledad",
  "autor_nombre": "Gabriel García Márquez",
  "nombre_usuario": "Ana Pérez",
  "documento_usuario": "1020304050",
  "fecha_prestamo": "2026-12-05",
  "fecha_devolucion_esperada": "2026-12-15",
  "fecha_devolucion_real": null,
  "estado": "ACTIVO"
}
```

**Préstamo rechazado** (libro sin ejemplares) — respuesta `400 Bad Request`:

```json
{
  "libro": ["El libro no tiene ejemplares disponibles."]
}
```

**Registrar una devolución** — `POST /api/prestamos/1/devolver/` (sin cuerpo). Respuesta `200 OK` con `"estado": "DEVUELTO"` y `"fecha_devolucion_real"` igual a la fecha de hoy. Si el préstamo ya estaba devuelto responde `400`:

```json
{
  "detail": "Este préstamo ya fue devuelto; no se puede devolver de nuevo."
}
```

**Eliminar un autor con libros** — `DELETE /api/autores/1/`, respuesta `409 Conflict`:

```json
{
  "detail": "No se puede eliminar el autor porque tiene libros registrados."
}
```

**Estadísticas** — `GET /api/estadisticas/`

```json
{
  "total_libros": 12,
  "total_ejemplares": 30,
  "prestamos_activos": 5,
  "prestamos_vencidos": 1,
  "autores_mas_prestados": [
    {"id": 1, "nombre": "Gabriel García Márquez", "total_prestamos": 7},
    {"id": 4, "nombre": "Isabel Allende", "total_prestamos": 3},
    {"id": 2, "nombre": "Rómulo Gallegos", "total_prestamos": 2}
  ]
}
```

## Reglas de negocio

Cuando una regla se incumple, la API responde `400` (o `409` en RN-07) con un mensaje en español que indica el campo o la causa.

| Código | Regla | Dónde se aplica |
|---|---|---|
| RN-01 | El ISBN tiene exactamente 13 dígitos numéricos y no se repite. | `LibroSerializer.validate_isbn` (y validador del modelo) |
| RN-02 | Los ejemplares disponibles nunca son negativos ni mayores que los totales. Si se reduce el total por debajo de los ejemplares prestados, se rechaza. | `LibroSerializer.validate_ejemplares_totales` y `update` con `F()`, más una restricción en la base de datos |
| RN-03 | Solo se presta un libro si tiene al menos un ejemplar disponible. | `PrestamoSerializer.validate` y `create` |
| RN-04 | La devolución esperada es posterior a la fecha del préstamo y como máximo 15 días después. | `PrestamoSerializer.validate` (y `Prestamo.clean` en el admin) |
| RN-05 | Un usuario (por documento) tiene como máximo 3 préstamos ACTIVOS. | `PrestamoSerializer.validate` |
| RN-06 | Al prestar, los disponibles bajan en 1; al devolver, suben en 1. Siempre dentro de `transaction.atomic()` y con `F()`. | `PrestamoSerializer.create` y acción `devolver` |
| RN-07 | No se elimina un autor con libros ni un libro con préstamos: responde `409`, no `500`. | `on_delete=PROTECT` + `EliminacionProtegidaMixin` |
| RN-08 | Un préstamo DEVUELTO no se puede volver a devolver ni editar. | Acción `devolver` y `PrestamoSerializer.validate` |

### Decisiones de diseño

- **Una regla, un solo lugar:** las validaciones de formato están en `catalogo/validators.py`; los modelos las usan (y con ellos el panel de administración) y los serializadores las reutilizan en sus métodos `validate_<campo>`.
- **Sin condiciones de carrera:** los cambios de inventario usan actualizaciones condicionales con `F()`. Por ejemplo, el préstamo solo descuenta si `ejemplares_disponibles > 0`, así dos pedidos simultáneos no se llevan el mismo último ejemplar.
- **Editar un préstamo:** solo se puede editar un préstamo ACTIVO, no se le puede cambiar el libro, y las fechas se vuelven a validar (RN-04).
- **Eliminar un préstamo:** si está ACTIVO, el ejemplar vuelve al inventario.
- **Panel de administración:** los préstamos se pueden consultar, pero se crean y se devuelven por la API, para que siempre se cumplan RN-03 a RN-08. Por la misma razón, los ejemplares de un libro existente se modifican por la API.
- **Estadísticas:** "autores con más préstamos" cuenta todos los préstamos (activos y devueltos) y muestra hasta 3 autores que tengan al menos uno.

## Colección de Postman

En `docs/BiblioRed.postman_collection.json` hay una colección lista para importar en Postman, con 51 peticiones y 92 verificaciones automáticas.

1. Inicia el servidor con `python manage.py runserver`.
2. En Postman: **Import** → selecciona el archivo `docs/BiblioRed.postman_collection.json`.
3. Abre la colección **BiblioRed API** y pulsa **Run collection** para ejecutarla completa, o envía las peticiones una por una.

| Carpeta | Qué prueba |
|---|---|
| 0. Inicio | Que el servidor responde; genera ISBN, documentos y fechas únicos para cada corrida |
| 1. Autores | CRUD, búsqueda y fecha de nacimiento no futura |
| 2. Libros | Creación, RN-01, año de publicación, filtros, búsqueda, orden, libros de un autor y 404 |
| 3. Préstamos | RN-03 a RN-06 y RN-08: préstamo, límite de 3 activos, fechas, edición, PUT no permitido y devolución |
| 4. Inventario y eliminación | RN-02 (ajuste de ejemplares) y RN-07 (409 al eliminar) |
| 5. Estadísticas | Indicadores generales y top 3 de autores |
| 6. Limpieza | Elimina todo lo que creó la corrida, en el orden que permiten las reglas |

La variable de colección `base_url` vale `http://127.0.0.1:8000/api`; cámbiala si el servidor corre en otra dirección.

## Pruebas

Las pruebas automatizadas están en el paquete `catalogo/tests/` y usan `django.test.TestCase` y `rest_framework.test.APITestCase`. Se ejecutan contra la base de datos de prueba que Django crea automáticamente, así que no dependen de los datos de `db.sqlite3`.

| Archivo | Qué prueba |
|---|---|
| `test_modelos.py` | `__str__`, valores por defecto, validadores, restricciones de la base de datos, `PROTECT` y panel de administración |
| `test_serializadores.py` | Validaciones de campo (`validate_<campo>`) y de objeto (`validate`), campos de solo lectura y protección contra condiciones de carrera |
| `test_api.py` | Endpoints, códigos HTTP, filtros, paginación, acciones personalizadas, estadísticas y reglas de negocio |

Cada prueba sigue el patrón Arrange - Act - Assert, verifica un solo comportamiento, crea sus datos con `setUpTestData` y construye las URL con `reverse()`.

### Ejecutar las pruebas

```bash
python manage.py test catalogo
```

### Medir la cobertura

```bash
coverage run --source=catalogo manage.py test catalogo
coverage report -m
coverage html   # genera htmlcov/ para revisar línea por línea (no se sube al repositorio)
```

### Resultado

98 pruebas: 0 fallos, 0 errores.

```
Name                                    Stmts   Miss  Cover   Missing
---------------------------------------------------------------------
catalogo\__init__.py                        0      0   100%
catalogo\admin.py                          30      0   100%
catalogo\apps.py                            5      0   100%
catalogo\migrations\0001_initial.py         9      0   100%
catalogo\migrations\__init__.py             0      0   100%
catalogo\models.py                         62      0   100%
catalogo\serializers.py                   105      2    98%   123, 125
catalogo\tests\__init__.py                  0      0   100%
catalogo\tests\test_api.py                289      0   100%
catalogo\tests\test_modelos.py            142      0   100%
catalogo\tests\test_serializadores.py     180      0   100%
catalogo\urls.py                            9      0   100%
catalogo\validators.py                     20      0   100%
catalogo\views.py                          77      0   100%
---------------------------------------------------------------------
TOTAL                                     928      2    99%
```

### Casos de prueba obligatorios

| ID | Prueba |
|---|---|
| CP-01 | `test_modelos`: `test_crear_libro_iguala_disponibles_a_totales` |
| CP-02 | `test_modelos`: `test_str_devuelve_el_nombre_del_autor`, `test_str_devuelve_el_titulo_del_libro`, `test_str_muestra_libro_usuario_y_estado` |
| CP-03 | `test_serializadores`: `test_isbn_con_12_digitos_no_es_valido`, `test_isbn_con_letras_no_es_valido` |
| CP-04 | `test_serializadores`: `test_isbn_repetido_no_es_valido` |
| CP-05 | `test_serializadores`: `test_anio_de_publicacion_futuro_no_es_valido`, `test_anio_de_publicacion_menor_a_1450_no_es_valido` |
| CP-06 | `test_serializadores`: `test_devolucion_anterior_al_prestamo_no_es_valida`, `test_devolucion_a_mas_de_15_dias_no_es_valida` |
| CP-07 | `test_api`: `test_crear_autor_responde_201`, `test_listar_autores_responde_200`, `test_consultar_autor_responde_200`, `test_actualizar_autor_responde_200`, `test_eliminar_autor_sin_libros_responde_204` |
| CP-08 | `test_api`: `test_eliminar_autor_con_libros_responde_409_y_no_lo_borra` |
| CP-09 | `test_api`: `test_crear_prestamo_valido_responde_201_y_descuenta_un_ejemplar` |
| CP-10 | `test_api`: `test_prestamo_de_libro_sin_ejemplares_responde_400_y_no_se_crea` |
| CP-11 | `test_api`: `test_cuarto_prestamo_activo_del_mismo_usuario_responde_400` |
| CP-12 | `test_api`: `test_devolver_prestamo_activo_responde_200_y_repone_el_ejemplar` |
| CP-13 | `test_api`: `test_devolver_prestamo_ya_devuelto_responde_400_sin_cambiar_ejemplares` |
| CP-14 | `test_api`: `test_filtro_por_genero_y_busqueda_por_titulo` |
| CP-15 | `test_api`: `test_disponibles_no_incluye_libros_sin_ejemplares` |
| CP-16 | `test_api`: `test_estadisticas_coinciden_con_los_datos` |
| CP-17 | `test_api`: `test_consultar_autor_inexistente_responde_404`, `test_consultar_libro_inexistente_responde_404`, `test_devolver_prestamo_inexistente_responde_404` |

Además de los casos obligatorios hay casos límite: devolución exactamente a 15 días, año de publicación igual al actual, ISBN con dígitos de otro alfabeto, préstamos devueltos que no cuentan para el límite de 3, cambios de inventario hechos entre la validación y el guardado (condiciones de carrera) y verificación de que los listados no tienen consultas N+1.
