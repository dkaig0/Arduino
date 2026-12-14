"""
Configuración del proyecto miproyecto.

Aquí se define cómo se conecta a la base de datos, qué aplicaciones se usan,
dónde están los templates y el idioma del sitio.
Archivo generado por 'django-admin startproject' con Django 6.1 y luego ajustado.
Documentación: https://docs.djangoproject.com/en/6.1/ref/settings/
"""

# os permite leer variables de entorno (valores que se definen fuera del código).
import os

# Path permite trabajar con rutas de carpetas sin preocuparse del sistema operativo.
from pathlib import Path

# CSP trae los valores especiales de la política de seguridad de contenido ('self', 'none'...).
from django.utils.csp import CSP

# Carpeta raíz del proyecto (donde está manage.py). Sirve para armar otras rutas.
BASE_DIR = Path(__file__).resolve().parent.parent


# Clave que Django usa para firmar la sesión, las cookies firmadas y los tokens CSRF.
# Se lee de la variable de entorno DJANGO_SECRET_KEY; si no existe se usa la de
# desarrollo. En un sistema real debe definirse la variable y mantenerse en secreto.
SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-zu%w)bc#0**6^^9%^qfp64xlv9kvp5s-yr*_a!lzr0-x#+s)zf',
)

# True muestra las páginas de error detalladas. En un sistema real va en False
# (se cambia con la variable de entorno DJANGO_DEBUG=False).
DEBUG = os.environ.get('DJANGO_DEBUG', 'True') == 'True'

# Direcciones (dominios) desde las que se puede entrar. Por defecto, solo este computador.
# En un servidor en la nube se define la variable DJANGO_ALLOWED_HOSTS con el dominio,
# por ejemplo "aquavida.cl,www.aquavida.cl", sin tocar el código.
ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

# Orígenes aceptados en los formularios POST enviados por HTTPS (protección CSRF).
CSRF_TRUSTED_ORIGINS = []

# Render (hosting en la nube) define RENDER_EXTERNAL_HOSTNAME con el dominio del servicio,
# por ejemplo "aquavida.onrender.com": se agrega solo, sin escribirlo en el código.
RENDER_EXTERNAL_HOSTNAME = os.environ.get('RENDER_EXTERNAL_HOSTNAME')
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    CSRF_TRUSTED_ORIGINS.append(f'https://{RENDER_EXTERNAL_HOSTNAME}')


# Aplicaciones activas en el proyecto.
INSTALLED_APPS = [
    # Panel de administración (/admin/).
    'django.contrib.admin',
    # Sistema de autenticación: login, logout, permisos y cifrado de contraseñas.
    'django.contrib.auth',
    # Registro de los modelos del proyecto; lo necesitan los permisos y el admin.
    'django.contrib.contenttypes',
    # Sesiones guardadas en la base de datos (tabla django_session).
    'django.contrib.sessions',
    # Sistema de avisos ("Usuario creado", "Medición eliminada").
    'django.contrib.messages',
    # Permite servir los archivos estáticos, como la hoja de estilos.
    'django.contrib.staticfiles',
    # Django REST Framework: herramientas para construir la API.
    'rest_framework',
    # La aplicación propia de este proyecto.
    'Agua',
]

# Capas por las que pasa cada visita antes y después de llegar a la vista.
MIDDLEWARE = [
    # Agrega protecciones básicas de seguridad a las respuestas.
    'django.middleware.security.SecurityMiddleware',
    # Sirve la hoja de estilos y demás archivos estáticos en el servidor de producción
    # (con DEBUG = False, Django no los sirve por sí mismo).
    'whitenoise.middleware.WhiteNoiseMiddleware',
    # Agrega la cabecera Content-Security-Policy (ver SECURE_CSP más abajo).
    'django.middleware.csp.ContentSecurityPolicyMiddleware',
    # Lee y escribe la cookie de sesión (sessionid) y carga la sesión desde la base.
    'django.contrib.sessions.middleware.SessionMiddleware',
    # Elige el idioma de cada visita: el que se eligió con el selector (cookie)
    # o, si no hay, el que pide el navegador (header Accept-Language).
    # Va después de la sesión y antes de CommonMiddleware, como pide la documentación de Django.
    'django.middleware.locale.LocaleMiddleware',
    # Tareas comunes, como normalizar las direcciones.
    'django.middleware.common.CommonMiddleware',
    # Protege los formularios contra envíos desde otros sitios (token CSRF).
    'django.middleware.csrf.CsrfViewMiddleware',
    # Deja en request.user la cuenta conectada, a partir de la sesión.
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    # Lleva los avisos de una página a la siguiente.
    'django.contrib.messages.middleware.MessageMiddleware',
    # Impide que el sitio se muestre dentro de un marco de otra página.
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


# Autenticación
# https://docs.djangoproject.com/en/6.1/topics/auth/customizing/

# El modelo de usuario de Django es Usuario (tabla usuario), no el que trae Django.
AUTH_USER_MODEL = 'Agua.Usuario'

# Backend que revisa usuario y contraseña: acepta el nombre o el correo (Agua/backends.py).
AUTHENTICATION_BACKENDS = ['Agua.backends.NombreOCorreoBackend']

# A dónde manda @login_required a quien no ha iniciado sesión (nombre de la ruta).
LOGIN_URL = 'login'
# A dónde se va después de iniciar sesión, si no se pidió otra página.
LOGIN_REDIRECT_URL = 'dashboard'

# Reglas que debe cumplir toda contraseña nueva (formularios de la app y de Django Admin).
AUTH_PASSWORD_VALIDATORS = [
    {
        # No puede parecerse al nombre de usuario ni al correo.
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
        'OPTIONS': {
            'user_attributes': ('nombre_usuario', 'email_usuario'),
            # Parecido máximo permitido (de 0 a 1). Django usa 0,7 y con eso aceptaba
            # "demo1234" para la cuenta "demo" (parecido 0,67). Con 0,5 se rechaza.
            'max_similarity': 0.5,
        },
    },
    # Mínimo 8 caracteres.
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    # No puede ser una contraseña de la lista de las más usadas.
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    # No puede ser solo números.
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# Caché
# Guarda en la memoria del servidor los intentos fallidos de inicio de sesión
# y los bloqueos temporales de cuentas (ver Agua/bloqueo.py), y por un rato las
# respuestas de las APIs externas Nominatim y Open-Meteo (ver Agua/servicios_externos.py).
# Cada dato se borra solo al vencer su tiempo; al reiniciar el servidor se pierden.
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
    }
}


# Sesiones
# https://docs.djangoproject.com/en/6.1/topics/http/sessions/

# Los datos de la sesión se guardan en la tabla django_session de MariaDB;
# el navegador solo guarda la cookie "sessionid" con un identificador aleatorio.
SESSION_ENGINE = 'django.contrib.sessions.backends.db'
# Duración de la sesión si se marca "Mantener sesión iniciada": 7 días, en segundos.
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
# JavaScript no puede leer la cookie de sesión (protege contra robo por XSS).
SESSION_COOKIE_HTTPONLY = True
# La cookie de sesión no viaja en peticiones iniciadas desde otros sitios.
SESSION_COOKIE_SAMESITE = 'Lax'
# Con HTTPS (en producción) estas dos deben ir en True para que las cookies
# solo viajen cifradas. En desarrollo se usa http://127.0.0.1, por eso van en False.
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG


# HTTPS en producción (ISO/IEC 27002, control 8.24: uso de criptografía)
# En desarrollo (DEBUG = True) se usa http://127.0.0.1 y estas opciones quedan apagadas.

# Toda visita por http:// se redirige a https://.
SECURE_SSL_REDIRECT = not DEBUG
# En la nube (Render), el HTTPS lo atiende un proxy que reenvía la visita a Django por
# HTTP y avisa con el header X-Forwarded-Proto que el original era HTTPS. Sin esto,
# Django creería que toda visita es HTTP y la redirigiría a HTTPS sin fin.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
# HSTS: el navegador recuerda por un año que este sitio solo se abre con HTTPS.
SECURE_HSTS_SECONDS = 0 if DEBUG else 60 * 60 * 24 * 365
# La regla anterior vale también para los subdominios.
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
# Permite inscribir el dominio en la lista de HTTPS obligatorio de los navegadores.
SECURE_HSTS_PRELOAD = not DEBUG


# Política de seguridad de contenido (CSP)
# Le dice al navegador de dónde puede cargar cada tipo de recurso. Si alguien
# lograra inyectar un <script> en una página, el navegador no lo ejecutaría:
# solo se aceptan scripts de este mismo sitio ('self'). Protección extra contra XSS.
SECURE_CSP = {
    # Por defecto, todo debe venir de este mismo sitio.
    'default-src': [CSP.SELF],
    # Scripts: solo archivos de este sitio, nunca código escrito dentro de la página.
    'script-src': [CSP.SELF],
    # Estilos: los de este sitio y los atributos style="..." que usan las plantillas
    # (por ejemplo, la posición de la marca en la escala de pH).
    'style-src': [CSP.SELF, CSP.UNSAFE_INLINE],
    # Imágenes de este sitio y las que vienen incrustadas en las hojas de estilo.
    'img-src': [CSP.SELF, 'data:'],
    # Ningún plugin (Flash, applets).
    'object-src': [CSP.NONE],
    # Nadie puede cambiar la dirección base de los enlaces de la página.
    'base-uri': [CSP.SELF],
    # Ninguna página puede mostrar este sitio dentro de un marco (anti-clickjacking).
    'frame-ancestors': [CSP.NONE],
    # Marcos que este sitio sí puede mostrar: solo el mapa de OpenStreetMap
    # de la ficha del tinaco (ver servicios_externos.url_mapa).
    'frame-src': ['https://www.openstreetmap.org'],
    # Los formularios solo pueden enviarse a este mismo sitio.
    'form-action': [CSP.SELF],
}

# Archivo donde Django empieza a buscar las rutas del sitio.
ROOT_URLCONF = 'miproyecto.urls'

# Configuración del sistema de plantillas HTML.
TEMPLATES = [
    {
        # Motor de plantillas propio de Django.
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        # Carpetas extra de templates; vacío porque están dentro de la aplicación.
        'DIRS': [],
        # True hace que Django busque en la carpeta templates de cada aplicación.
        'APP_DIRS': True,
        'OPTIONS': {
            # Datos que quedan disponibles en todas las plantillas.
            'context_processors': [
                # Deja disponible el objeto request.
                'django.template.context_processors.request',
                # Deja disponibles {{ user }} (la cuenta conectada) y {{ perms }} (sus permisos).
                'django.contrib.auth.context_processors.auth',
                # Deja disponibles los avisos para mostrarlos en base.html.
                'django.contrib.messages.context_processors.messages',
                # Deja disponibles el idioma actual y la lista de idiomas, para el selector.
                'django.template.context_processors.i18n',
                # Indica si hay que mostrar la ventana de cookies (Agua/context_processors.py).
                'Agua.context_processors.aviso_cookies',
                # Versión de estilos.css, para que el navegador no use una copia vieja.
                'Agua.context_processors.version_css',
            ],
        },
    },
]

# Punto de entrada que usaría un servidor real para ejecutar el sitio.
WSGI_APPLICATION = 'miproyecto.wsgi.application'


# Base de datos
# MariaDB de XAMPP (base "bd"). Las tablas del negocio se crean con bd_tinacos.sql;
# las de Django (auth, admin, sesiones) las crea "python manage.py migrate".
# Se usa un backend propio porque Django 6.1 no acepta MariaDB 10.4.

DATABASES = {
    # "default" es la conexión que se usa si no se indica otra.
    'default': {
        # Backend propio, definido en miproyecto/mariadb_xampp/base.py.
        'ENGINE': 'miproyecto.mariadb_xampp',
        # Los datos de conexión se leen de variables de entorno (DB_NAME, DB_USER,
        # DB_PASSWORD, DB_HOST, DB_PORT). Así, en un servidor en la nube la contraseña
        # no queda escrita en el código. Si no están definidas se usan los valores de XAMPP.
        # Nombre de la base en phpMyAdmin.
        'NAME': os.environ.get('DB_NAME', 'bd'),
        # Usuario de MariaDB; en XAMPP viene root sin contraseña.
        'USER': os.environ.get('DB_USER', 'root'),
        'PASSWORD': os.environ.get('DB_PASSWORD', ''),
        # El servidor corre en este mismo computador.
        'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
        # Puerto por defecto de MariaDB y MySQL.
        'PORT': os.environ.get('DB_PORT', '3306'),
        'OPTIONS': {
            # Codificación que admite tildes y la letra ñ.
            'charset': 'utf8mb4',
            # Modo estricto: MariaDB avisa en vez de recortar datos en silencio.
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}

# En la nube (Render) la base es PostgreSQL y su dirección completa llega en la variable
# DATABASE_URL (postgresql://usuario:clave@servidor:puerto/base). Si existe, reemplaza
# a la configuración de MariaDB. Las tablas del negocio las crea el comando crear_tablas.
if os.environ.get('DATABASE_URL'):
    import dj_database_url

    # conn_max_age reutiliza la conexión 10 minutos en vez de abrir una por visita.
    DATABASES['default'] = dj_database_url.config(conn_max_age=600)


# Idioma y zona horaria
# https://docs.djangoproject.com/en/6.1/topics/i18n/

# Idioma por defecto: español. Se usa cuando la visita no eligió idioma
# y su navegador no pide uno de los disponibles.
LANGUAGE_CODE = 'es'

# Idiomas entre los que se puede cambiar con el selector de la barra lateral.
# Cada nombre va escrito en su propio idioma, para que cualquiera reconozca el suyo.
# Las traducciones al inglés están en Agua/locale/en/LC_MESSAGES/django.po
# (y su versión compilada django.mo, que es la que lee Django).
LANGUAGES = [
    ('es', 'Español'),
    ('en', 'English'),
]

# Zona horaria usada para mostrar y guardar las fechas.
TIME_ZONE = 'America/Santiago'

# Activa el sistema de traducciones.
USE_I18N = True

# Fechas en hora local, igual que las muestra phpMyAdmin.
USE_TZ = False


# Archivos estáticos (CSS, JavaScript, imágenes)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

# Dirección desde la que se sirven; por ejemplo /static/Agua/estilos.css.
STATIC_URL = 'static/'
# Carpeta donde "python manage.py collectstatic" junta todos los archivos estáticos
# (los de la app y los de Django Admin) para que WhiteNoise los sirva en producción.
STATIC_ROOT = BASE_DIR / 'staticfiles'
# WhiteNoise guarda además una versión comprimida de cada archivo (gzip y brotli).
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}


# Correo
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

if DEBUG:
    MAILERS = {
        'default': {
            # En desarrollo los correos se escriben en la consola en vez de enviarse.
            'BACKEND': 'django.core.mail.backends.console.EmailBackend',
        },
    }
else:
    MAILERS = {
        'default': {
            # En producción se envían por un servidor SMTP real, con conexión cifrada (TLS).
            'BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
            # Los datos del servidor se leen de variables de entorno, no del código.
            'OPTIONS': {
                'host': os.environ.get('EMAIL_HOST', 'localhost'),
                'port': int(os.environ.get('EMAIL_PORT', '587')),
                'username': os.environ.get('EMAIL_USER', ''),
                'password': os.environ.get('EMAIL_PASSWORD', ''),
                'use_tls': True,
            },
        },
    }


# Bitácora de seguridad (ISO/IEC 27002, controles 8.15 y 8.16; OWASP A09)
# Los eventos de ingreso, salida y bloqueo (Agua/auditoria.py y Agua/bloqueo.py)
# se escriben en el archivo seguridad.log, junto a manage.py, y en la consola.
LOGGING = {
    'version': 1,
    # No se apagan los registros que ya traen Django y otras librerías.
    'disable_existing_loggers': False,
    'formatters': {
        # Cada línea: fecha y hora, nivel (INFO o WARNING) y el mensaje.
        'seguridad': {'format': '{asctime} {levelname} {message}', 'style': '{'},
    },
    'handlers': {
        'archivo_seguridad': {
            'class': 'logging.FileHandler',
            'filename': BASE_DIR / 'seguridad.log',
            'encoding': 'utf-8',
            # El archivo se crea recién cuando llega el primer evento.
            'delay': True,
            'formatter': 'seguridad',
        },
        'consola': {'class': 'logging.StreamHandler', 'formatter': 'seguridad'},
    },
    'loggers': {
        'Agua.seguridad': {
            'handlers': ['archivo_seguridad', 'consola'],
            'level': 'INFO',
            # No se repite en el registro general de Django.
            'propagate': False,
        },
    },
}

# Configuración de Django REST Framework.
# La API no usa la sesión del sitio web: cada petición trae su propio token JWT.
REST_FRAMEWORK = {
    # Cada petición a la API se identifica con un JWT en el header Authorization (Agua/autenticacion.py).
    "DEFAULT_AUTHENTICATION_CLASSES": ["Agua.autenticacion.JWTAutenticacion"],
    # Por defecto todo endpoint exige token, y crear/modificar/eliminar exige rol Administrador (Agua/permisos.py).
    "DEFAULT_PERMISSION_CLASSES": ["Agua.permisos.AdministradorOSoloLectura"],
}

# Minutos que dura un JWT antes de vencer. Después hay que pedir uno nuevo en /api/token/.
JWT_MINUTOS_VALIDEZ = 60

# Las pruebas usan un runner propio que crea las tablas de los modelos managed = False
# en la base de prueba (ver Agua/runner_pruebas.py).
TEST_RUNNER = "Agua.runner_pruebas.RunnerTablasExistentes"