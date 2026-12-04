"""
Pruebas de la API REST: autenticación JWT, permisos por rol y CRUD contra la base de datos.

Corren en una base de prueba (test_bd) que Django crea y borra sola; la base real no se toca.
Se ejecutan con:  python manage.py test Agua

Cubren las pruebas que pide la pauta:
- Funcionales: GET, POST, PUT y DELETE.
- Seguridad: usuario autenticado, no autenticado y restricción de acceso por rol.
- Integración: API con base de datos, con autenticación y con serializers.
"""

# datetime y timedelta arman los Id (que son fechas) y tokens vencidos.
from datetime import datetime, timedelta, timezone

# Decimal se usa para comparar el pH guardado en la base, que es un DecimalField.
from decimal import Decimal

# mock reemplaza la consulta a las APIs externas, para no depender de internet.
from unittest import mock

import jwt
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import override_settings

# APITestCase es el TestCase de Django con un cliente que entiende JSON y headers.
from rest_framework.test import APITestCase

from .autenticacion import generar_token
from .models import ROL_ADMINISTRADOR, Medicion, Rol, Tinaco, Ubicacion, Usuario
from .servicios_externos import ErrorServicioExterno

# Contraseña de las cuentas de prueba.
CLAVE = "clave-de-prueba"


# Hasher rápido solo para las pruebas: el real (PBKDF2) es lento a propósito.
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BaseApiTest(APITestCase):
    """Crea los datos de prueba: un Administrador y un Usuario, cada uno con un tinaco y una medición."""

    @classmethod
    def setUpTestData(cls):
        # Se ejecuta una vez por clase; cada prueba ve estos datos y sus cambios se deshacen al terminar.
        rol_admin = Rol.objects.create(rol=ROL_ADMINISTRADOR)
        rol_usuario = Rol.objects.create(rol="Usuario")
        # Los Id se dan a mano porque son fechas y deben ser distintos.
        cls.admin = Usuario.objects.create(
            id_usuario=datetime(2026, 1, 1, 9, 0), nombre_usuario="admin",
            email_usuario="admin@prueba.cl", password=make_password(CLAVE), rol=rol_admin,
        )
        cls.lector = Usuario.objects.create(
            id_usuario=datetime(2026, 1, 2, 9, 0), nombre_usuario="lector",
            email_usuario="lector@prueba.cl", password=make_password(CLAVE), rol=rol_usuario,
        )
        cls.tinaco_admin = Tinaco.objects.create(
            id_tinaco=datetime(2026, 1, 3, 9, 0), nombre_tinaco="Del admin",
            capacidad_tinaco=1000, usuario=cls.admin,
        )
        cls.tinaco_lector = Tinaco.objects.create(
            id_tinaco=datetime(2026, 1, 4, 9, 0), nombre_tinaco="Del lector",
            capacidad_tinaco=500, usuario=cls.lector,
        )
        Ubicacion.objects.create(
            id_ubicacion=datetime(2026, 1, 3, 9, 1), region="Metropolitana", ciudad="Santiago",
            comuna="Providencia", calle="Av. Los Leones", numero=1250, tinaco=cls.tinaco_admin,
        )
        cls.medicion_admin = Medicion.objects.create(
            id_medicion=datetime(2026, 1, 5, 9, 0), ph_medicion=Decimal("7.20"),
            agua_medicion=Decimal("800"), fecha_medicion=datetime(2026, 1, 5, 9, 0),
            tinaco=cls.tinaco_admin,
        )
        cls.medicion_lector = Medicion.objects.create(
            id_medicion=datetime(2026, 1, 6, 9, 0), ph_medicion=Decimal("6.00"),
            agua_medicion=Decimal("300"), fecha_medicion=datetime(2026, 1, 6, 9, 0),
            tinaco=cls.tinaco_lector,
        )

    def setUp(self):
        # La caché guarda los intentos fallidos de ingreso (bloqueo.py) y el clima:
        # se limpia para que una prueba no herede el bloqueo ni los datos de otra.
        cache.clear()

    def autenticar(self, usuario):
        """Pone el header Authorization: Bearer <token> en todas las peticiones siguientes."""
        token, _ = generar_token(usuario)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    @staticmethod
    def url_medicion(medicion):
        """Dirección de una medición: el Id (fecha) escrito como 20 dígitos."""
        return f"/api/mediciones/{medicion.pk:%Y%m%d%H%M%S%f}/"

    @staticmethod
    def url_clima(tinaco):
        return f"/api/tinacos/{tinaco.pk:%Y%m%d%H%M%S%f}/clima/"


class TokenTests(BaseApiTest):
    """POST /api/token/: entrega el JWT solo con credenciales correctas."""

    def test_credenciales_correctas_entregan_token(self):
        respuesta = self.client.post(
            "/api/token/", {"usuario": "admin", "password": CLAVE}, format="json"
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["tipo"], "Bearer")
        self.assertEqual(respuesta.data["usuario"]["rol"], ROL_ADMINISTRADOR)
        # El token es válido y pertenece a la cuenta que inició sesión.
        datos = jwt.decode(respuesta.data["access"], settings.SECRET_KEY, algorithms=["HS256"])
        self.assertEqual(datos["sub"], self.admin.id_usuario.isoformat())

    def test_tambien_acepta_el_correo(self):
        respuesta = self.client.post(
            "/api/token/", {"usuario": "lector@prueba.cl", "password": CLAVE}, format="json"
        )
        self.assertEqual(respuesta.status_code, 200)

    def test_password_incorrecta_responde_401(self):
        respuesta = self.client.post(
            "/api/token/", {"usuario": "admin", "password": "otra"}, format="json"
        )
        self.assertEqual(respuesta.status_code, 401)
        self.assertNotIn("access", respuesta.data)

    def test_tres_intentos_fallidos_bloquean_la_cuenta(self):
        # Mismo bloqueo que el login web (backends.py y bloqueo.py).
        for _ in range(2):
            respuesta = self.client.post(
                "/api/token/", {"usuario": "admin", "password": "otra"}, format="json"
            )
            self.assertEqual(respuesta.status_code, 401)
        # El tercer intento fallido bloquea la cuenta y ya responde 429.
        respuesta = self.client.post(
            "/api/token/", {"usuario": "admin", "password": "otra"}, format="json"
        )
        self.assertEqual(respuesta.status_code, 429)
        # Bloqueada: ni siquiera la contraseña correcta sirve durante 1 minuto.
        respuesta = self.client.post(
            "/api/token/", {"usuario": "admin", "password": CLAVE}, format="json"
        )
        self.assertEqual(respuesta.status_code, 429)
        self.assertIn("bloqueada", str(respuesta.data["detail"]))

    def test_faltan_campos_responde_400(self):
        respuesta = self.client.post("/api/token/", {"usuario": "admin"}, format="json")
        self.assertEqual(respuesta.status_code, 400)
        # El serializer indica qué campo falta.
        self.assertIn("password", respuesta.data)


class SeguridadTests(BaseApiTest):
    """Usuario no autenticado, token inválido y restricciones por rol."""

    def test_sin_token_responde_401(self):
        respuesta = self.client.get("/api/mediciones/")
        self.assertEqual(respuesta.status_code, 401)
        # El header le indica al cliente que debe usar un token Bearer.
        self.assertIn("Bearer", respuesta["WWW-Authenticate"])

    def test_token_alterado_responde_401(self):
        token, _ = generar_token(self.admin)
        # Se cambia el último carácter: la firma deja de calzar.
        alterado = token[:-1] + ("A" if token[-1] != "A" else "B")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {alterado}")
        self.assertEqual(self.client.get("/api/mediciones/").status_code, 401)

    def test_token_firmado_con_otra_clave_responde_401(self):
        falso = jwt.encode(
            {"sub": self.admin.id_usuario.isoformat(), "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
            "una-clave-que-no-es-la-del-servidor-1234567890",
            algorithm="HS256",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {falso}")
        self.assertEqual(self.client.get("/api/mediciones/").status_code, 401)

    def test_token_vencido_responde_401(self):
        vencido = jwt.encode(
            {"sub": self.admin.id_usuario.isoformat(), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {vencido}")
        respuesta = self.client.get("/api/mediciones/")
        self.assertEqual(respuesta.status_code, 401)
        self.assertIn("expiró", str(respuesta.data["detail"]))

    def test_usuario_solo_ve_las_mediciones_de_sus_tinacos(self):
        self.autenticar(self.lector)
        respuesta = self.client.get("/api/mediciones/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.data), 1)
        self.assertEqual(respuesta.data[0]["tinaco"], self.tinaco_lector.pk)

    def test_usuario_no_ve_una_medicion_ajena(self):
        self.autenticar(self.lector)
        respuesta = self.client.get(self.url_medicion(self.medicion_admin))
        # 404 y no 403: no se revela que la medición existe.
        self.assertEqual(respuesta.status_code, 404)

    def test_usuario_no_puede_crear(self):
        self.autenticar(self.lector)
        respuesta = self.client.post(
            "/api/mediciones/",
            {"ph_medicion": "7.00", "agua_medicion": "100", "tinaco": self.tinaco_lector.pk.isoformat()},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 403)
        # No se guardó nada.
        self.assertEqual(Medicion.objects.count(), 2)

    def test_usuario_no_puede_eliminar_ni_su_propia_medicion(self):
        self.autenticar(self.lector)
        respuesta = self.client.delete(self.url_medicion(self.medicion_lector))
        self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(Medicion.objects.filter(pk=self.medicion_lector.pk).exists())

    def test_usuario_no_ve_el_clima_de_un_tinaco_ajeno(self):
        self.autenticar(self.lector)
        respuesta = self.client.get(self.url_clima(self.tinaco_admin))
        self.assertEqual(respuesta.status_code, 404)

    def test_clima_sin_token_responde_401(self):
        self.assertEqual(self.client.get(self.url_clima(self.tinaco_admin)).status_code, 401)


class CrudAdministradorTests(BaseApiTest):
    """GET, POST, PUT y DELETE con el rol Administrador, revisando lo que queda en la base."""

    def setUp(self):
        super().setUp()
        self.autenticar(self.admin)

    def test_get_lista_todas_las_mediciones(self):
        respuesta = self.client.get("/api/mediciones/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.data), 2)
        # Ordenadas de la más nueva a la más antigua, como define el modelo.
        self.assertEqual(respuesta.data[0]["ph_medicion"], "6.00")

    def test_post_crea_la_medicion_en_la_base(self):
        respuesta = self.client.post(
            "/api/mediciones/",
            {"ph_medicion": "7.50", "agua_medicion": "600.00", "tinaco": self.tinaco_admin.pk.isoformat()},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(Medicion.objects.count(), 3)
        self.assertTrue(Medicion.objects.filter(ph_medicion=Decimal("7.50")).exists())

    def test_post_con_ph_fuera_de_escala_responde_400(self):
        respuesta = self.client.post(
            "/api/mediciones/",
            {"ph_medicion": "15", "agua_medicion": "100", "tinaco": self.tinaco_admin.pk.isoformat()},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("ph_medicion", respuesta.data)

    def test_post_con_mas_agua_que_la_capacidad_responde_400(self):
        respuesta = self.client.post(
            "/api/mediciones/",
            {"ph_medicion": "7", "agua_medicion": "5000", "tinaco": self.tinaco_admin.pk.isoformat()},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn("agua_medicion", respuesta.data)

    def test_put_actualiza_la_medicion(self):
        respuesta = self.client.put(
            self.url_medicion(self.medicion_admin),
            {
                "ph_medicion": "8.10",
                "agua_medicion": "900.00",
                "fecha_medicion": "2026-01-05T09:00:00",
                "tinaco": self.tinaco_admin.pk.isoformat(),
            },
            format="json",
        )
        self.assertEqual(respuesta.status_code, 200)
        self.medicion_admin.refresh_from_db()
        self.assertEqual(self.medicion_admin.ph_medicion, Decimal("8.10"))

    def test_delete_borra_la_medicion(self):
        respuesta = self.client.delete(self.url_medicion(self.medicion_admin))
        self.assertEqual(respuesta.status_code, 204)
        self.assertFalse(Medicion.objects.filter(pk=self.medicion_admin.pk).exists())

    def test_get_de_un_id_inexistente_responde_404(self):
        respuesta = self.client.get("/api/mediciones/20000101000000000000/")
        self.assertEqual(respuesta.status_code, 404)

    def test_metodo_no_permitido_responde_405(self):
        respuesta = self.client.patch(self.url_medicion(self.medicion_admin), {}, format="json")
        self.assertEqual(respuesta.status_code, 405)

    @mock.patch("Agua.api_views.clima_de_ubicacion")
    def test_clima_con_token_responde_200(self, clima_falso):
        clima_falso.return_value = {"actual": {"temperatura": 20}, "alertas": []}
        respuesta = self.client.get(self.url_clima(self.tinaco_admin))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data["tinaco"], "Del admin")

    @mock.patch("Agua.api_views.clima_de_ubicacion")
    def test_clima_con_api_externa_caida_responde_504(self, clima_falso):
        clima_falso.side_effect = ErrorServicioExterno("Open-Meteo no respondió a tiempo.", codigo_http=504)
        respuesta = self.client.get(self.url_clima(self.tinaco_admin))
        self.assertEqual(respuesta.status_code, 504)


class LoginWebTests(BaseApiTest):
    """El login del sitio web y la API revisan las credenciales con el mismo backend de Django."""

    def test_login_web_correcto_redirige_al_dashboard(self):
        respuesta = self.client.post("/login/", {"username": "admin", "password": CLAVE})
        self.assertRedirects(respuesta, "/", fetch_redirect_response=False)

    def test_login_web_incorrecto_muestra_el_error(self):
        respuesta = self.client.post("/login/", {"username": "admin", "password": "otra"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Usuario o contraseña incorrectos.")


class IdiomaTests(BaseApiTest):
    """El sitio y la API cambian entre español e inglés."""

    def test_api_responde_en_ingles_si_el_cliente_lo_pide(self):
        # El header Accept-Language es la forma estándar de pedir un idioma a una API.
        self.client.credentials(HTTP_AUTHORIZATION="Bearer token-falso", HTTP_ACCEPT_LANGUAGE="en")
        respuesta = self.client.get("/api/mediciones/")
        self.assertEqual(respuesta.status_code, 401)
        self.assertEqual(str(respuesta.data["detail"]), "Invalid token.")

    def test_api_responde_en_espanol_por_defecto(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer token-falso")
        respuesta = self.client.get("/api/mediciones/")
        self.assertEqual(str(respuesta.data["detail"]), "Token inválido.")

    def test_permiso_denegado_en_ingles(self):
        self.autenticar(self.lector)
        respuesta = self.client.delete(
            self.url_medicion(self.medicion_lector), HTTP_ACCEPT_LANGUAGE="en"
        )
        self.assertEqual(respuesta.status_code, 403)
        self.assertIn("only the Administrator role", str(respuesta.data["detail"]))

    def test_selector_cambia_el_login_a_ingles(self):
        # El selector ES / EN envía un POST a /i18n/setlang/ con el idioma elegido.
        respuesta = self.client.post("/i18n/setlang/", {"language": "en", "next": "/login/"})
        self.assertRedirects(respuesta, "/login/", fetch_redirect_response=False)
        # Django guarda la elección en la cookie django_language.
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")
        pagina = self.client.get("/login/")
        self.assertContains(pagina, '<html lang="en">')
        self.assertContains(pagina, "Sign in")
        self.assertContains(pagina, "Username or email")

    def test_dashboard_en_ingles_y_de_vuelta_a_espanol(self):
        self.client.post("/login/", {"username": "admin", "password": CLAVE})
        self.client.post("/i18n/setlang/", {"language": "en", "next": "/"})
        pagina = self.client.get("/")
        self.assertContains(pagina, "Tank dashboard")
        self.assertContains(pagina, "Administrator")
        self.assertContains(pagina, "Drinkable")
        # Volver al español con el mismo selector.
        self.client.post("/i18n/setlang/", {"language": "es", "next": "/"})
        pagina = self.client.get("/")
        self.assertContains(pagina, "Dashboard de tinacos")
        self.assertContains(pagina, "Bebible")

    def test_mensaje_de_error_del_login_web_en_ingles(self):
        self.client.post("/i18n/setlang/", {"language": "en", "next": "/login/"})
        respuesta = self.client.post("/login/", {"username": "admin", "password": "otra"})
        self.assertContains(respuesta, "Incorrect username or password.")


class PoliticaDeContenidoTests(BaseApiTest):
    """La política CSP bloquea recursos de otros sitios, salvo el mapa de OpenStreetMap."""

    @mock.patch("Agua.views.clima_de_ubicacion")
    def test_la_ficha_permite_solo_el_mapa_de_openstreetmap(self, clima_falso):
        clima_falso.return_value = {
            "coordenadas": {"latitud": -33.44, "longitud": -70.6, "precision": "calle"},
            "actual": {"hora": None, "temperatura": 20, "humedad": 50, "precipitacion": 0,
                       "viento": 3, "descripcion": "Despejado"},
            "pronostico": [],
            "alertas": [],
            "fuentes": {"coordenadas": "Nominatim", "clima": "Open-Meteo"},
        }
        self.client.post("/login/", {"username": "admin", "password": CLAVE})
        # Ficha web del tinaco: /tinaco/<Id como 20 dígitos>/
        respuesta = self.client.get(f"/tinaco/{self.tinaco_admin.pk:%Y%m%d%H%M%S%f}/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "openstreetmap.org/export/embed.html")
        politica = respuesta["Content-Security-Policy"]
        self.assertIn("frame-src https://www.openstreetmap.org", politica)
        self.assertIn("default-src 'self'", politica)
