"""
Serializers de la API.

Un serializer es para la API lo que un formulario es para las páginas HTML:
convierte un modelo en JSON para enviarlo, y revisa el JSON que llega
antes de guardarlo en la base de datos.
"""

# serializers trae los tipos de campo y la clase ModelSerializer.
from rest_framework import serializers

# gettext (abreviado _) traduce el mensaje de error al idioma de la petición.
from django.utils.translation import gettext as _

# El modelo que traduce este serializer.
from .models import Medicion


class MedicionSerializer(serializers.ModelSerializer):
    """Traduce mediciones a JSON y valida las que llegan por la API."""

    # El pH se limita a la escala real, igual que en MedicionForm.
    ph_medicion = serializers.DecimalField(
        max_digits=4, decimal_places=2, min_value=0, max_value=14
    )
    # El agua medida no puede ser negativa.
    agua_medicion = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=0
    )

    class Meta:
        # Modelo del que salen los campos.
        model = Medicion
        # Se incluyen todas las columnas de la tabla.
        fields = "__all__"
        # El Id lo pone el servidor con la fecha y hora; quien llama no lo puede elegir.
        read_only_fields = ["id_medicion"]

    def validate(self, datos):
        """Revisa lo que depende de dos campos: el agua no puede superar la capacidad del tinaco."""
        # Aquí cada campo ya pasó su propia revisión, y tinaco ya es un objeto Tinaco.
        tinaco = datos["tinaco"]
        if datos["agua_medicion"] > tinaco.capacidad_tinaco:
            # El diccionario indica a qué campo pertenece el error.
            raise serializers.ValidationError(
                {
                    "agua_medicion": _("El tinaco solo almacena %(litros)s litros.")
                    % {"litros": tinaco.capacidad_tinaco}
                }
            )
        # Si todo está bien, se devuelven los datos para que save() los use.
        return datos


class CredencialesSerializer(serializers.Serializer):
    """Valida el JSON que llega a POST /api/token/ para pedir un JWT.

    No es un ModelSerializer porque no lee ni guarda una tabla: solo revisa
    que vengan los dos campos antes de comprobar la contraseña.
    """

    # Nombre de usuario o correo, igual que en el login del sitio web.
    usuario = serializers.CharField(max_length=30)
    # write_only: la contraseña se recibe, pero nunca se devuelve en una respuesta.
    # trim_whitespace=False: los espacios son parte de la contraseña y no se borran.
    password = serializers.CharField(write_only=True, trim_whitespace=False)
