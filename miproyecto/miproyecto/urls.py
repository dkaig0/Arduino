"""
Rutas principales del proyecto: el primer archivo que Django revisa al llegar una visita.
"""

# include permite derivar las direcciones a las rutas de una aplicación.
from django.urls import include, path

urlpatterns = [
    # Vista de Django que cambia el idioma (/i18n/setlang/): la usa el selector ES / EN.
    path("i18n/", include("django.conf.urls.i18n")),
    # Todo el sitio lo atiende la aplicación Agua (ver Agua/urls.py).
    path("", include("Agua.urls")),
]
