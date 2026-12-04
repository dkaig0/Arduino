"""
Autenticación con JWT (JSON Web Token) para la API.

El sitio web recuerda a la persona con una cookie de sesión, pero una API REST
no guarda estado: cada petición debe traer su propia credencial. Por eso la API usa JWT:

1. El cliente envía usuario y contraseña a POST /api/token/ y recibe un token.
2. En cada petición siguiente envía el header:  Authorization: Bearer <token>
3. JWTAutenticacion (esta clase) revisa la firma y la fecha de vencimiento del token
   y carga el usuario correspondiente desde la tabla usuario.

Un JWT tiene tres partes separadas por puntos: encabezado.datos.firma.
Los datos se pueden leer (no van cifrados), pero no se pueden modificar sin que
la firma deje de calzar, porque la firma se calcula con la SECRET_KEY del servidor.
Se usa la librería PyJWT y la clase base de autenticación de Django REST Framework.
"""

# datetime arma la fecha de emisión y de vencimiento del token (en hora UTC, como pide el estándar).
from datetime import datetime, timedelta, timezone

# PyJWT: crea (encode) y verifica (decode) los tokens.
import jwt

# settings trae la SECRET_KEY con la que se firman los tokens y la duración configurada.
from django.conf import settings

# check_password compara una contraseña escrita con el hash guardado en la base.
from django.contrib.auth.hashers import check_password

# Q permite buscar por nombre O por correo.
from django.db.models import Q

# gettext (abreviado _) traduce los mensajes de error al idioma de la petición.
from django.utils.translation import gettext as _

# BaseAuthentication es la clase que DRF pide extender para crear un sistema de autenticación propio.
from rest_framework.authentication import BaseAuthentication

# AuthenticationFailed hace que DRF responda 401 Unauthorized con el mensaje indicado.
from rest_framework.exceptions import AuthenticationFailed

from .models import Usuario

# Algoritmo de firma: HMAC con SHA-256, el más usado para tokens firmados con una clave secreta.
ALGORITMO = "HS256"

# Palabra que va antes del token en el header Authorization.
PREFIJO = "Bearer"


def verificar_credenciales(identificador, clave):
    """Devuelve el usuario si el nombre (o correo) y la contraseña son correctos; si no, None.

    La usan el login del sitio web y el endpoint /api/token/, así las dos entradas
    aplican exactamente la misma regla.
    """
    # Se busca una cuenta cuyo nombre O cuyo correo coincida.
    usuario = (
        Usuario.objects.select_related("rol")
        .filter(Q(nombre_usuario=identificador) | Q(email_usuario=identificador))
        .first()
    )
    # Debe existir la cuenta y la contraseña debe coincidir con el hash guardado.
    if usuario is not None and check_password(clave, usuario.password_usuario):
        return usuario
    return None


def generar_token(usuario):
    """Crea un JWT firmado para el usuario. Devuelve el token y los segundos que dura."""
    ahora = datetime.now(timezone.utc)
    duracion = timedelta(minutes=settings.JWT_MINUTOS_VALIDEZ)
    datos = {
        # sub (subject): a quién pertenece el token. Es el Id del usuario, que en este proyecto es una fecha.
        "sub": usuario.id_usuario.isoformat(),
        # Datos informativos para el cliente; el rol real siempre se vuelve a leer de la base.
        "nombre": usuario.nombre_usuario,
        "rol": usuario.rol.rol,
        # iat (issued at): cuándo se emitió.
        "iat": ahora,
        # exp (expiration): cuándo vence. PyJWT rechaza el token automáticamente después de esta hora.
        "exp": ahora + duracion,
    }
    # encode arma el token y lo firma con la SECRET_KEY.
    token = jwt.encode(datos, settings.SECRET_KEY, algorithm=ALGORITMO)
    return token, int(duracion.total_seconds())


class JWTAutenticacion(BaseAuthentication):
    """Lee el header Authorization: Bearer <token> y entrega el usuario dueño del token."""

    def authenticate(self, request):
        """DRF llama a este método en cada petición a la API.

        Devuelve (usuario, datos_del_token) si el token es válido,
        None si la petición no trae token, o lanza AuthenticationFailed (401) si el token es inválido.
        """
        # Django guarda el header Authorization como HTTP_AUTHORIZATION.
        encabezado = request.META.get("HTTP_AUTHORIZATION", "")
        # split separa "Bearer abc.def.ghi" en ["Bearer", "abc.def.ghi"].
        partes = encabezado.split()

        # Sin header (o con otro tipo de credencial): la petición queda sin usuario.
        # Después, los permisos deciden si eso basta o si se responde 401.
        if not partes or partes[0] != PREFIJO:
            return None
        # "Bearer" solo, o con espacios de más, es un header mal formado.
        if len(partes) != 2:
            raise AuthenticationFailed(_("El header debe tener la forma: Authorization: Bearer <token>."))

        token = partes[1]
        try:
            # decode revisa la firma y el vencimiento; si algo no calza, lanza una excepción.
            # algorithms se indica siempre, para no aceptar tokens firmados con otro algoritmo.
            datos = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITMO])
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed(_("El token expiró. Pide uno nuevo en /api/token/."))
        except jwt.InvalidTokenError:
            # Firma incorrecta, token alterado o texto que no es un JWT.
            raise AuthenticationFailed(_("Token inválido."))

        # Se busca al usuario del token. Si su cuenta fue eliminada, el token ya no sirve.
        try:
            id_usuario = datetime.fromisoformat(datos["sub"])
            usuario = Usuario.objects.select_related("rol").get(pk=id_usuario)
        except (KeyError, ValueError, Usuario.DoesNotExist):
            raise AuthenticationFailed(_("El usuario del token ya no existe."))

        # DRF guarda el primer valor en request.user y el segundo en request.auth.
        return (usuario, datos)

    def authenticate_header(self, request):
        """Texto del header WWW-Authenticate.

        Si este método devuelve algo, DRF responde 401 (no autenticado) en vez de 403
        cuando falta el token, y le indica al cliente qué tipo de credencial se espera.
        """
        return f'{PREFIJO} realm="api"'
