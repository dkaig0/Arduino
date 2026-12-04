"""Configuración de la aplicación Agua dentro del proyecto."""

# AppConfig es la clase base con la que Django describe cada aplicación.
from django.apps import AppConfig

# gettext_lazy: el nombre se traduce al idioma de quien abre el panel de administración.
from django.utils.translation import gettext_lazy as _


class AguaConfig(AppConfig):
    """Datos básicos de la aplicación."""

    # Nombre de la carpeta de la aplicación, tal como aparece en INSTALLED_APPS.
    name = 'Agua'
    # Nombre que se muestra en Django Admin ("Agua" en español, "Water" en inglés).
    verbose_name = _("Agua")

    def ready(self):
        """Django la ejecuta una vez, cuando el proyecto ya está cargado."""
        # Al importar auditoria se conectan sus funciones a las señales de ingreso
        # y salida de Django, y desde ese momento se escribe la bitácora de seguridad.
        from . import auditoria  # noqa: F401
