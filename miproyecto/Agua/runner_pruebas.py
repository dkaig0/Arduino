"""
Runner de pruebas para modelos con managed = False.

Las tablas reales de este proyecto se crean con bd_tinacos.sql, por eso los modelos
tienen managed = False y Django nunca las crea. Pero las pruebas no usan la base real:
Django crea una base aparte y vacía ("test_bd"), corre las pruebas ahí y la borra al final.
En esa base vacía las tablas no existirían.

Este runner, solo mientras corren las pruebas, marca los modelos como administrados
para que Django cree sus tablas en test_bd. La base real "bd" no se toca.
Se activa en settings.py con TEST_RUNNER.
"""

# apps permite recorrer los modelos de una aplicación.
from django.apps import apps

# DiscoverRunner es el runner normal de Django; aquí solo se le agrega un paso.
from django.test.runner import DiscoverRunner

# override_settings cambia una configuración solo dentro de un bloque with.
from django.test.utils import override_settings


class RunnerTablasExistentes(DiscoverRunner):
    """Igual al runner de Django, pero crea las tablas de los modelos managed = False en test_bd."""

    def setup_databases(self, **kwargs):
        # Modelos de la aplicación Agua que Django normalmente no administra.
        self.no_administrados = [
            modelo for modelo in apps.get_app_config("Agua").get_models() if not modelo._meta.managed
        ]
        # Solo durante las pruebas pasan a ser administrados.
        for modelo in self.no_administrados:
            modelo._meta.managed = True
        # Sin migraciones para Agua, Django crea las tablas directamente desde los modelos.
        with override_settings(MIGRATION_MODULES={"Agua": None}):
            return super().setup_databases(**kwargs)

    def teardown_databases(self, old_config, **kwargs):
        # Primero se borra test_bd y después los modelos vuelven a su estado original.
        super().teardown_databases(old_config, **kwargs)
        for modelo in self.no_administrados:
            modelo._meta.managed = False
