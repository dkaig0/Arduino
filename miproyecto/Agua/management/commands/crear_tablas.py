"""
Comando "python manage.py crear_tablas".

En el computador local las tablas del negocio se crean con bd_tinacos.sql en phpMyAdmin.
En la nube (Render) no hay phpMyAdmin, así que este comando las crea a partir de los
modelos, solo si todavía no existen. Como los modelos tienen managed = False,
"migrate" nunca las crea: por eso hace falta este paso.

Se ejecuta ANTES de migrate, porque la tabla django_admin_log de Django apunta a usuario.
"""

from django.core.management.base import BaseCommand
from django.db import connection

from Agua.models import Medicion, Rol, Tinaco, Ubicacion, Usuario

# Orden de creación según las llaves foráneas: primero las tablas a las que otras apuntan.
MODELOS = [Rol, Usuario, Tinaco, Medicion, Ubicacion]


class Command(BaseCommand):
    help = "Crea las tablas del negocio (rol, usuario, tinaco, medicion, ubicacion) si no existen."

    def handle(self, *args, **options):
        existentes = set(connection.introspection.table_names())
        creadas = 0
        # schema_editor traduce el modelo al CREATE TABLE del motor (PostgreSQL, MariaDB, ...).
        with connection.schema_editor() as editor:
            for modelo in MODELOS:
                tabla = modelo._meta.db_table
                if tabla in existentes:
                    self.stdout.write(f"  {tabla}: ya existe")
                    continue
                editor.create_model(modelo)
                creadas += 1
                self.stdout.write(f"  {tabla}: creada")
        self.stdout.write(self.style.SUCCESS(f"Tablas del negocio listas ({creadas} creadas)."))
