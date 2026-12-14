# AquaVida

Sistema web y API REST para monitorear la calidad del agua de tinacos. Registra el pH que mide un sensor conectado a un Arduino UNO, indica si el agua es bebible (pH entre 6,5 y 8,5) y muestra el clima de la ubicación de cada tinaco. Está disponible en español e inglés.

Proyecto de la asignatura Programación Back End (INACAP), alineado con el **ODS 6: Agua limpia y saneamiento**.

**Tecnologías:** Django 6.1 · Django REST Framework 3.18 · JWT (PyJWT) · MariaDB 10.4 (XAMPP) · Nominatim y Open-Meteo.

---

## Requisitos

- Python 3.12 o superior (probado con 3.14).
- XAMPP con MariaDB (o MySQL) en el puerto 3306.
- Git.

## Instalación

1. **Clonar el repositorio.**
   ```bash
   git clone https://github.com/dkaig0/Arduino.git
   cd Arduino
   ```
2. **Crear y activar un entorno virtual** en la raíz del repositorio (ahí lo busca la configuración de VS Code incluida en `.vscode/`).
   ```bash
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # macOS / Linux
   ```
3. **Entrar al proyecto e instalar las dependencias.** Desde aquí, todos los comandos se ejecutan dentro de `miproyecto/`.
   ```bash
   cd miproyecto
   pip install -r requirements.txt
   ```
4. **Crear la base de datos.** Inicia MySQL en el panel de XAMPP y abre phpMyAdmin. Crea una base llamada `bd` (cotejamiento `utf8mb4_unicode_ci`), selecciónala y, en la pestaña **Importar**, carga el archivo `bd_tinacos.sql`. El script borra las tablas que existan, crea las 5 tablas del negocio y carga datos de ejemplo.
5. **Crear las tablas de Django** (usuarios y permisos, panel de administración y sesiones). Va después del script, porque el script las borra para empezar desde cero.
   ```bash
   python manage.py migrate
   ```
6. **Levantar el servidor.**
   ```bash
   python manage.py runserver
   ```
   El sitio queda en <http://127.0.0.1:8000/> y el panel de administración en <http://127.0.0.1:8000/admin/>.

## Cuentas de ejemplo

| Usuario | Contraseña | Rol | Puede |
| --- | --- | --- | --- |
| `demo` | `demo1234` | Administrador | Ver todo; crear, editar y eliminar usuarios, tinacos, mediciones y ubicaciones; entrar a `/admin/` |
| `user` | `user1234` | Usuario | Solo ver sus propios tinacos |

Tras 3 contraseñas incorrectas seguidas, la cuenta queda bloqueada 1 minuto. El bloqueo rige en el sitio web, en el panel de administración y en la API.

## Idioma

- **Sitio web y panel de administración:** usa los botones **ES / EN** de la barra lateral (o arriba del formulario de ingreso). La elección queda guardada en una cookie.
- **API:** envía el header `Accept-Language: en` para recibir los mensajes en inglés; sin ese header responde en español.

Las traducciones están en `Agua/locale/en/LC_MESSAGES/django.po`. Django lee la versión compilada `django.mo`, que ya viene incluida. Si cambias textos, regenera ambos archivos con [GNU gettext](https://mlocati.github.io/articles/gettext-iconv-windows.html) instalado:

```bash
django-admin makemessages -l en
# edita las traducciones (msgstr) en django.po
django-admin compilemessages
```

## API REST

Todas las rutas de la API, salvo la del token, exigen el header `Authorization: Bearer <token>`.

| Método | Endpoint | Qué hace | Quién puede |
| --- | --- | --- | --- |
| POST | `/api/token/` | Entrega un JWT a cambio de usuario y contraseña | Cualquiera |
| GET | `/api/mediciones/` | Lista las mediciones | Cualquier cuenta (cada una ve las suyas) |
| POST | `/api/mediciones/` | Registra una medición | Administrador |
| GET | `/api/mediciones/<id>/` | Muestra una medición | Cualquier cuenta |
| PUT | `/api/mediciones/<id>/` | Reemplaza una medición | Administrador |
| DELETE | `/api/mediciones/<id>/` | Borra una medición | Administrador |
| GET | `/api/tinacos/<id>/clima/` | Clima, pronóstico y alertas del tinaco | Cualquier cuenta (sus tinacos) |

Los Id son la fecha y hora de creación escrita como 20 dígitos. Por ejemplo, el tinaco creado el 01-08-2026 a las 09:15:00 es `20260801091500000000`.

### Ejemplo de uso (Git Bash, macOS o Linux)

```bash
# 1. Pedir el token (dura 60 minutos)
curl -X POST http://127.0.0.1:8000/api/token/ \
     -H "Content-Type: application/json" \
     -d '{"usuario": "demo", "password": "demo1234"}'
# → {"access": "eyJhbGciOi...", "tipo": "Bearer", "expira_en_segundos": 3600, ...}

# 2. Usarlo en cada petición
TOKEN="pega-aquí-el-valor-de-access"
curl http://127.0.0.1:8000/api/mediciones/ -H "Authorization: Bearer $TOKEN"

# 3. Registrar una medición (solo Administrador)
curl -X POST http://127.0.0.1:8000/api/mediciones/ \
     -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"ph_medicion": "7.30", "agua_medicion": "650", "tinaco": "2026-08-01T09:15:00"}'

# 4. Clima del tinaco, con los mensajes en inglés
curl http://127.0.0.1:8000/api/tinacos/20260801091500000000/clima/ \
     -H "Authorization: Bearer $TOKEN" -H "Accept-Language: en"
```

En Postman o Thunder Client: haz el POST a `/api/token/` con el JSON del paso 1 y copia el valor de `access`. Después, en la pestaña **Auth** de cada petición, elige **Bearer Token** y pega ese valor.

### Códigos de respuesta

| Código | Cuándo |
| --- | --- |
| 200, 201, 204 | Lectura o actualización correcta, medición creada, medición borrada |
| 400 | Datos inválidos (pH fuera de 0 a 14, más agua que la capacidad del tinaco, campos faltantes) |
| 401 | Sin token, token vencido o inválido, credenciales incorrectas |
| 429 | Cuenta bloqueada 1 minuto por 3 intentos fallidos de `/api/token/` |
| 403 | La cuenta de rol Usuario intenta crear, modificar o borrar |
| 404 | No existe, o pertenece a un tinaco de otra cuenta |
| 405 | Método no permitido |
| 502, 504 | Nominatim u Open-Meteo fallaron o no respondieron a tiempo |

## APIs externas

- **[Nominatim](https://nominatim.org/release-docs/latest/api/Search/)** (OpenStreetMap) convierte la dirección del tinaco en coordenadas. Datos © OpenStreetMap contributors, licencia ODbL.
- **[Open-Meteo](https://open-meteo.com/en/docs)** entrega el clima actual y el pronóstico de 3 días en esas coordenadas. Licencia CC BY 4.0.

Ninguna de las dos pide API key. Las respuestas se guardan en caché: las coordenadas por 24 horas y el clima por 15 minutos.

## Pruebas

```bash
python manage.py test Agua
```

Las 49 pruebas cubren el CRUD de la API, la autenticación JWT, el bloqueo por intentos fallidos, los permisos por rol, la integración con las APIs externas (simuladas, sin internet), el cambio de idioma y la política de seguridad de contenido (CSP). Corren en una base temporal `test_bd` que Django crea y borra sola, así que MariaDB debe estar encendido. La base `bd` no se toca.

## Estructura

```
miproyecto/
├── bd_tinacos.sql            script de la base de datos y datos de ejemplo
├── requirements.txt
├── miproyecto/
│   ├── settings.py           configuración (base de datos, DRF, JWT, idiomas)
│   ├── urls.py
│   └── mariadb_xampp/        backend para usar MariaDB 10.4 con Django 6.1
└── Agua/                     la aplicación
    ├── models.py             tablas, regla de agua bebible y usuario de Django
    ├── backends.py           login con nombre o correo
    ├── bloqueo.py            bloqueo tras 3 intentos fallidos
    ├── admin.py              panel de administración
    ├── views.py              páginas web (HTML)
    ├── api_views.py          API REST (JSON)
    ├── serializers.py        validación y conversión a JSON
    ├── autenticacion.py      credenciales y JWT
    ├── permisos.py           permisos por rol de la API
    ├── servicios_externos.py Nominatim y Open-Meteo
    ├── forms.py              formularios web
    ├── templates/Agua/       plantillas HTML
    ├── locale/en/            traducción al inglés
    └── tests.py, test_api.py pruebas automatizadas
```

## Publicación en Render

El repositorio trae un archivo `render.yaml` que crea en [Render](https://render.com) el sitio web y su base de datos PostgreSQL en un solo paso. En Render no se usa MariaDB: cuando existe la variable `DATABASE_URL`, el proyecto se conecta a PostgreSQL.

1. Crea una cuenta en <https://render.com> (se puede entrar con la cuenta de GitHub) y autoriza el acceso al repositorio.
2. En el panel elige **New → Blueprint**, selecciona este repositorio y confirma con **Apply**.
3. Render instala las dependencias de `miproyecto/requirements-render.txt` y prepara la base:
   - `collectstatic` junta los archivos estáticos (los sirve WhiteNoise);
   - `crear_tablas` crea las 5 tablas del negocio, que en local crea `bd_tinacos.sql`;
   - `migrate` crea las tablas de Django;
   - `cargar_demo` carga los datos de ejemplo, solo si la base está vacía.
4. Al terminar, el sitio queda en `https://<nombre-del-servicio>.onrender.com`, con las mismas cuentas de ejemplo (`demo` / `demo1234` y `user` / `user1234`).

Cada `git push` a `main` vuelve a publicar el sitio solo. Render genera una `DJANGO_SECRET_KEY` aleatoria y deja `DJANGO_DEBUG=False`, así que el sitio funciona solo por HTTPS.

**Límites del plan gratuito:** el sitio se suspende tras 15 minutos sin visitas, y la primera visita siguiente tarda cerca de un minuto en despertarlo. La base PostgreSQL gratuita vence 30 días después de crearla; luego hay 14 días para pasarla a un plan pagado antes de que Render la borre.

**Seguridad del sitio publicado:** cualquiera puede entrar con las cuentas de ejemplo. Para usar otras contraseñas, define `DEMO_CLAVE_ADMIN` y `DEMO_CLAVE_USUARIO` en el panel de Render antes de la primera publicación, o cámbialas desde `/admin/`.

## Configuración para producción

- `DJANGO_SECRET_KEY`: si no existe, se usa la clave de desarrollo escrita en `settings.py`. Con ella se firman las cookies, los tokens CSRF y los tokens JWT.
- `DJANGO_DEBUG=False`: con `DEBUG` activo se muestran detalles internos cuando hay un error. Activa además HTTPS obligatorio y HSTS.
- `DJANGO_ALLOWED_HOSTS`: el dominio real del sitio. En Render se agrega solo, a partir de `RENDER_EXTERNAL_HOSTNAME`.
- `DATABASE_URL`: dirección de una base PostgreSQL; sin ella se usa la MariaDB local.
- La caché (bloqueos de cuentas y respuestas de las APIs externas) vive en la memoria del proceso; con varios servidores habría que usar una compartida (por ejemplo, Redis).

## Informe

El informe técnico de la evaluación está en [`docs/AquaVida_Informe_Tecnico.pdf`](docs/AquaVida_Informe_Tecnico.pdf).
