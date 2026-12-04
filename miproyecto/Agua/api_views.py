"""
Vistas de la API REST.

A diferencia de views.py, estas vistas no devuelven páginas HTML sino datos en JSON,
pensados para otros programas (por ejemplo, el Arduino que envía las lecturas).

Seguridad (configurada en settings.py, en REST_FRAMEWORK):
- Autenticación: cada petición debe traer un JWT en el header Authorization (ver autenticacion.py).
- Autorización: el rol Usuario solo lee, y solo lo de sus tinacos; el Administrador puede todo (ver permisos.py).
La única vista pública es token(), porque es donde se obtiene el JWT.
"""

# status tiene los códigos HTTP con nombre (201, 400, 404...), para no escribir números sueltos.
from rest_framework import status

# api_view convierte una función normal en una vista de la API e indica qué verbos acepta.
# authentication_classes y permission_classes cambian la seguridad de una vista en particular.
from rest_framework.decorators import api_view, authentication_classes, permission_classes

# AllowAny deja pasar a cualquiera, aunque no traiga token.
from rest_framework.permissions import AllowAny

# Response es la respuesta de DRF: recibe datos de Python y los entrega en el formato que se pidió.
from rest_framework.response import Response

# authenticate revisa usuario y contraseña con el backend del proyecto (backends.py),
# el mismo del login web: acepta nombre o correo y bloquea tras 3 intentos fallidos.
from django.contrib.auth import authenticate

# gettext (abreviado _) traduce los mensajes al idioma que pide el cliente
# (header Accept-Language) o al que eligió en el sitio web.
from django.utils.translation import gettext as _

# Segundos de bloqueo que le quedan a una cuenta.
from . import bloqueo

# Creación del JWT.
from .autenticacion import generar_token

# Mismo texto que muestra el login web cuando la cuenta está bloqueada.
from .forms import mensaje_bloqueo

# Los modelos que se consultan y los serializers que los traducen.
from .models import Medicion, Tinaco
from .serializers import CredencialesSerializer, MedicionSerializer

# Integración con las APIs externas Nominatim y Open-Meteo.
from .servicios_externos import ErrorServicioExterno, clima_de_ubicacion

# La misma regla del sitio web: qué tinacos puede ver cada cuenta.
from .views import tinacos_visibles


def mediciones_visibles(usuario):
    """El administrador ve todas las mediciones; el resto, solo las de sus propios tinacos."""
    if usuario.es_admin():
        return Medicion.objects.all()
    # tinaco__usuario recorre la relación: mediciones cuyo tinaco tiene a este usuario como responsable.
    return Medicion.objects.filter(tinaco__usuario=usuario)


# ---------------------------------------------------------------
# Obtener el token (público)
# ---------------------------------------------------------------


@api_view(["POST"])
# Lista vacía: esta vista no intenta leer un token, porque aquí es donde se pide.
@authentication_classes([])
# Cualquiera puede llamarla; si las credenciales están mal, simplemente no recibe token.
@permission_classes([AllowAny])
def token(request):
    """POST recibe usuario y contraseña y, si son correctos, entrega un JWT."""
    serializer = CredencialesSerializer(data=request.data)
    # Faltan campos o vienen vacíos: 400 Bad Request con el detalle de cada campo.
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    # validated_data tiene los datos ya revisados por el serializer.
    identificador = serializer.validated_data["usuario"]
    # authenticate() devuelve la cuenta si los datos son correctos, o None si no lo son
    # (también None si la cuenta está bloqueada). Cada intento fallido suma para el bloqueo.
    usuario = authenticate(
        request, username=identificador, password=serializer.validated_data["password"]
    )
    # Como en el login web, se revisa si la cuenta quedó (o ya estaba) bloqueada.
    segundos = bloqueo.segundos_restantes(identificador)
    if segundos:
        # 429 Too Many Requests: demasiados intentos fallidos; hay que esperar.
        return Response(
            {"detail": mensaje_bloqueo(segundos)},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    if usuario is None:
        # 401 Unauthorized. No se dice si falló el usuario o la contraseña, para no dar pistas.
        return Response(
            {"detail": _("Usuario o contraseña incorrectos.")},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    access, segundos = generar_token(usuario)
    # 200 OK con el token y la forma de usarlo.
    return Response(
        {
            "access": access,
            # Se envía en cada petición como:  Authorization: Bearer <access>
            "tipo": "Bearer",
            "expira_en_segundos": segundos,
            "usuario": {"nombre": usuario.nombre_usuario, "rol": usuario.rol.rol},
        }
    )


# ---------------------------------------------------------------
# Mediciones (CRUD)
# ---------------------------------------------------------------


@api_view(["GET", "POST"])
def medicion_lista(request):
    """GET lista las mediciones visibles para la cuenta; POST crea una nueva (solo Administrador)."""
    # request.user es el usuario dueño del token (lo puso JWTAutenticacion).
    if request.method == "GET":
        # Se traen las que esta cuenta puede ver, ya ordenadas de la más nueva a la más antigua.
        mediciones = mediciones_visibles(request.user)
        # many=True avisa que se traduce una lista y no una sola medición.
        serializer = MedicionSerializer(mediciones, many=True)
        # Sin status se responde 200 OK.
        return Response(serializer.data)

    if request.method == "POST":
        # Si la cuenta no es Administrador, el permiso ya respondió 403 antes de llegar aquí.
        # request.data trae el JSON que envió quien llama.
        serializer = MedicionSerializer(data=request.data)
        if serializer.is_valid():
            # Se escribe la medición en la base.
            serializer.save()
            # 201 Created: se creó un registro nuevo; se devuelve tal como quedó guardado.
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        # 400 Bad Request: los datos venían mal; se devuelve qué falló en cada campo.
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET", "PUT", "DELETE"])
def medicion_detalle(request, medicion_id):
    """GET muestra una medición, PUT la reemplaza y DELETE la borra (estos dos, solo Administrador)."""
    # Se busca solo entre las mediciones que esta cuenta puede ver.
    # Si es de un tinaco ajeno, se responde 404 igual que si no existiera: así no se revela que existe.
    try:
        medicion = mediciones_visibles(request.user).get(pk=medicion_id)
    except Medicion.DoesNotExist:
        # 404 Not Found: no hay ninguna medición con ese Id (o no es visible para esta cuenta).
        return Response(
            {"detail": _("No existe una medición con ese Id.")}, status=status.HTTP_404_NOT_FOUND
        )

    if request.method == "GET":
        serializer = MedicionSerializer(medicion)
        return Response(serializer.data)

    if request.method == "PUT":
        # Se le pasa la medición existente Y los datos nuevos: así save() actualiza en vez de crear.
        serializer = MedicionSerializer(medicion, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    if request.method == "DELETE":
        medicion.delete()
        # 204 No Content: se borró y no queda nada que devolver.
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------
# Clima del tinaco (API externa)
# ---------------------------------------------------------------


@api_view(["GET"])
def tinaco_clima(request, tinaco_id):
    """GET entrega el clima en la ubicación del tinaco, consultando Nominatim y Open-Meteo."""
    # Se busca el tinaco solo entre los que esta cuenta puede ver (su ubicación es un dato privado).
    try:
        tinaco = tinacos_visibles(request.user).get(pk=tinaco_id)
    except Tinaco.DoesNotExist:
        return Response(
            {"detail": _("No existe un tinaco con ese Id.")}, status=status.HTTP_404_NOT_FOUND
        )

    # Sin dirección no hay dónde buscar el clima.
    ubicacion = tinaco.ubicacion()
    if ubicacion is None:
        return Response(
            {"detail": _("El tinaco no tiene una ubicación registrada.")},
            status=status.HTTP_404_NOT_FOUND,
        )

    # Se consultan las APIs externas; si fallan, se responde con el código que trae el error.
    try:
        clima = clima_de_ubicacion(ubicacion)
    except ErrorServicioExterno as error:
        # 404 si no se encontró la dirección, 502 si el servicio falló, 504 si no respondió.
        return Response({"detail": error.mensaje}, status=error.codigo_http)

    # 200 OK: los datos del tinaco más lo que entregaron las dos APIs.
    return Response(
        {
            "id_tinaco": tinaco.id_tinaco,
            "tinaco": str(tinaco),
            "direccion": str(ubicacion),
            **clima,
        }
    )
