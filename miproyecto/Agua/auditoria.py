"""
Bitácora de seguridad: registro de los eventos de ingreso al sistema.

ISO/IEC 27002 (controles 8.15 "Registro" y 8.16 "Monitoreo") y OWASP (A09:
fallas de registro y monitoreo) piden dejar constancia de los eventos de
seguridad para poder detectar un ataque y analizarlo después.

Aquí se anotan los ingresos correctos, los ingresos fallidos y los cierres de
sesión, usando las señales que envía el sistema de autenticación de Django.
El bloqueo de una cuenta se anota en bloqueo.py.

Los mensajes van al registro "Agua.seguridad"; settings.py (LOGGING) los
escribe en el archivo seguridad.log y en la consola.
"""

# logging es el módulo estándar de Python para escribir registros.
import logging

# Señales que Django envía al iniciar sesión, al fallar el ingreso y al cerrar sesión.
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed

# receiver conecta una función a una señal.
from django.dispatch import receiver

# Registro donde se escriben los eventos de seguridad.
registro = logging.getLogger("Agua.seguridad")


def ip_de(request):
    """Dirección IP desde la que llegó la petición, si se conoce."""
    # REMOTE_ADDR la completa el servidor web con la IP del navegador.
    if request is None:
        return "desconocida"
    return request.META.get("REMOTE_ADDR", "desconocida")


@receiver(user_login_failed)
def ingreso_fallido(sender, credentials, request=None, **kwargs):
    """Django la llama cuando un intento de ingreso no se acepta."""
    # credentials trae lo que se escribió en el campo usuario; Django ya
    # reemplazó la contraseña por asteriscos, así que nunca llega a la bitácora.
    # %r escribe el texto entre comillas y convierte los saltos de línea en \n:
    # así nadie puede inventar líneas falsas en la bitácora (inyección en registros).
    registro.warning(
        "Ingreso fallido: usuario=%r ip=%s", credentials.get("username"), ip_de(request)
    )


@receiver(user_logged_in)
def ingreso_correcto(sender, request, user, **kwargs):
    """Django la llama cuando alguien inicia sesión."""
    registro.info("Ingreso correcto: usuario=%r ip=%s", user.nombre_usuario, ip_de(request))


@receiver(user_logged_out)
def cierre_de_sesion(sender, request, user, **kwargs):
    """Django la llama cuando alguien cierra sesión."""
    # user es None si la sesión ya había vencido; entonces no hay nada que anotar.
    if user is not None:
        registro.info("Cierre de sesión: usuario=%r ip=%s", user.nombre_usuario, ip_de(request))
