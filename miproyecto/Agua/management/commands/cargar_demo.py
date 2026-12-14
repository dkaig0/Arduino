"""
Comando "python manage.py cargar_demo".

Carga los mismos datos de ejemplo que bd_tinacos.sql (2 roles, 2 cuentas, 3 tinacos con
su ubicación y 9 mediciones), pero solo si la base está vacía: si ya hay roles, no hace
nada, así no borra ni duplica lo que se haya registrado en el sitio publicado.

Contraseñas de las cuentas de ejemplo: demo / demo1234 (Administrador) y
user / user1234 (Usuario). Se pueden cambiar con las variables de entorno
DEMO_CLAVE_ADMIN y DEMO_CLAVE_USUARIO antes de la primera carga.
"""

import os
from datetime import datetime
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction

from Agua.models import ROL_ADMINISTRADOR, ROL_USUARIO, Medicion, Rol, Tinaco, Ubicacion, Usuario


def fecha(texto):
    """'2026-08-01 09:15' -> datetime: los Id del proyecto son fechas."""
    return datetime.strptime(texto, "%Y-%m-%d %H:%M")


TINACOS = [
    # Id, nombre, capacidad, dueño, ubicación (Id, comuna, calle, número), mediciones (fecha, pH, litros)
    ("2026-08-01 09:15", "Tinaco Norte", 1100, "demo",
     ("2026-08-01 09:16", "Providencia", "Av. Los Leones", 1250),
     [("2026-09-15 16:15", "7.40", "980"), ("2026-09-16 00:15", "7.10", "910"), ("2026-09-16 08:15", "7.20", "870")]),
    ("2026-08-03 11:40", "Tinaco Sur", 750, "user",
     ("2026-08-03 11:41", "La Florida", "Av. Vicuña Mackenna", 7110),
     [("2026-09-15 16:10", "6.40", "700"), ("2026-09-16 00:10", "6.00", "640"), ("2026-09-16 08:10", "5.80", "590")]),
    ("2026-08-05 16:20", "Tinaco Comedor", 1500, "demo",
     ("2026-08-05 16:21", "Maipú", "Av. Pajaritos", 2455),
     [("2026-09-15 16:05", "8.30", "1320"), ("2026-09-16 00:05", "8.60", "1180"), ("2026-09-16 08:05", "8.90", "1050")]),
]


class Command(BaseCommand):
    help = "Carga los datos de ejemplo de bd_tinacos.sql si la base no tiene roles."

    @transaction.atomic
    def handle(self, *args, **options):
        if Rol.objects.exists():
            self.stdout.write("La base ya tiene datos: no se carga nada.")
            return

        admin = Rol.objects.create(rol=ROL_ADMINISTRADOR)
        lector = Rol.objects.create(rol=ROL_USUARIO)
        cuentas = {
            "demo": Usuario.objects.create(
                id_usuario=fecha("2026-08-01 09:00"), nombre_usuario="demo", email_usuario="demo@aquavida.cl",
                password=make_password(os.environ.get("DEMO_CLAVE_ADMIN", "demo1234")), rol=admin,
            ),
            "user": Usuario.objects.create(
                id_usuario=fecha("2026-08-02 10:30"), nombre_usuario="user", email_usuario="user@aquavida.cl",
                password=make_password(os.environ.get("DEMO_CLAVE_USUARIO", "user1234")), rol=lector,
            ),
        }
        for id_tinaco, nombre, capacidad, dueno, lugar, mediciones in TINACOS:
            tinaco = Tinaco.objects.create(
                id_tinaco=fecha(id_tinaco), nombre_tinaco=nombre, capacidad_tinaco=capacidad, usuario=cuentas[dueno]
            )
            id_lugar, comuna, calle, numero = lugar
            Ubicacion.objects.create(
                id_ubicacion=fecha(id_lugar), region="Metropolitana de Santiago", ciudad="Santiago",
                comuna=comuna, calle=calle, numero=numero, tinaco=tinaco,
            )
            for momento, ph, litros in mediciones:
                Medicion.objects.create(
                    id_medicion=fecha(momento), ph_medicion=Decimal(ph), agua_medicion=Decimal(litros),
                    fecha_medicion=fecha(momento), tinaco=tinaco,
                )
        self.stdout.write(self.style.SUCCESS("Datos de ejemplo cargados: 2 cuentas, 3 tinacos, 9 mediciones."))
