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

## Pruebas

Las pruebas automatizadas se ejecutan con:

```bash
python manage.py test catalogo
```

El reporte de cobertura se agrega en la Parte 2 de la prueba.
