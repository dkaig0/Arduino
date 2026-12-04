"""
Permisos de la API (autorización).

La autenticación (autenticacion.py) responde "¿quién eres?".
Los permisos responden "¿qué puedes hacer?", según el rol de la cuenta:

- Sin token válido:  nada (401 Unauthorized).
- Rol Usuario:       solo leer (GET), y solo lo de sus propios tinacos.
- Rol Administrador: leer, crear, modificar y eliminar todo.

Son las mismas reglas que aplica el sitio web con requiere_sesion y requiere_admin.
"""

# BasePermission es la clase que DRF pide extender para crear permisos propios.
# SAFE_METHODS son los métodos que solo leen: GET, HEAD y OPTIONS.
from rest_framework.permissions import SAFE_METHODS, BasePermission

# gettext_lazy: el mensaje se define al cargar la clase y se traduce recién al responder.
from django.utils.translation import gettext_lazy as _


class AdministradorOSoloLectura(BasePermission):
    """Exige un token válido; además, crear, modificar y eliminar es solo para el Administrador."""

    # Mensaje del 403 Forbidden cuando una cuenta de solo lectura intenta escribir.
    message = _(
        "Tu cuenta es de solo lectura: solo el rol Administrador puede crear, modificar o eliminar."
    )

    def has_permission(self, request, view):
        """DRF lo llama antes de ejecutar la vista. True deja pasar; False corta la petición."""
        # Sin token válido, request.user es el usuario anónimo de Django: no hay acceso.
        # DRF responde 401 porque la petición no trajo credenciales.
        if not request.user or not request.user.is_authenticated:
            return False
        # Leer está permitido para cualquier cuenta con sesión.
        if request.method in SAFE_METHODS:
            return True
        # Escribir (POST, PUT, PATCH, DELETE) solo lo puede hacer el Administrador.
        return request.user.es_admin()
