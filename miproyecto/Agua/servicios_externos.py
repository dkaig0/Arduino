"""
Consumo de APIs externas.

Este es el único archivo del proyecto que se comunica con servicios de internet:

1. Nominatim (OpenStreetMap): convierte la dirección del tinaco
   (calle, número y comuna) en coordenadas (latitud y longitud).
   Documentación: https://nominatim.org/release-docs/latest/api/Search/
2. Open-Meteo: con esas coordenadas entrega el clima actual y el pronóstico.
   Documentación: https://open-meteo.com/en/docs

Las dos APIs son públicas y gratuitas: no piden registro ni API key.
Las vistas (views.py y api_views.py) solo llaman a clima_de_ubicacion()
y no necesitan saber cómo se hacen las consultas por dentro.
"""

# hashlib arma una clave corta y sin espacios a partir de la dirección, para la caché.
import hashlib

# time.sleep permite esperar un segundo entre dos consultas seguidas a Nominatim.
import time

# date y datetime convierten las fechas de texto que llegan en el JSON a fechas de Python.
from datetime import date, datetime

# requests es la librería que hace las peticiones HTTP a las APIs externas.
import requests

# cache guarda respuestas por un tiempo, para no repetir la misma consulta en cada visita.
from django.core.cache import cache

# date_format escribe una fecha al estilo del idioma activo ("5 de diciembre" o "December 5").
from django.utils.formats import date_format

# Traducción: get_language dice el idioma activo; gettext traduce al momento;
# gettext_lazy traduce recién al mostrarse (para textos definidos al cargar el archivo).
from django.utils.translation import get_language, gettext, gettext_lazy

# ---------------------------------------------------------------
# Configuración de las APIs
# ---------------------------------------------------------------

# Endpoint de búsqueda de direcciones de Nominatim.
URL_NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Endpoint de pronóstico de Open-Meteo.
URL_OPEN_METEO = "https://api.open-meteo.com/v1/forecast"

# Headers que se envían en cada consulta.
HEADERS = {
    # Nominatim exige que cada programa se identifique con un User-Agent propio;
    # si se usa el que trae requests por defecto, puede bloquear las consultas.
    "User-Agent": "AquaVida/1.0 (proyecto academico)",
    # Pide los nombres de lugares en español.
    "Accept-Language": "es",
}

# Segundos máximos de espera por respuesta: si el servicio no contesta, la página no queda colgada.
TIEMPO_ESPERA = 8

# Cuánto se guardan las respuestas en la caché, en segundos.
# Una dirección no cambia de lugar: sus coordenadas se guardan un día completo.
CACHE_COORDENADAS = 60 * 60 * 24
# El clima sí cambia: se guarda 15 minutos (Open-Meteo actualiza sus datos cada 15 minutos).
CACHE_CLIMA = 60 * 15

# Días de pronóstico que se piden a Open-Meteo.
DIAS_PRONOSTICO = 3

# Límites con los que se generan las alertas para el tinaco.
TEMPERATURA_CALOR = 30
TEMPERATURA_HELADA = 0
PROBABILIDAD_LLUVIA = 60

# Open-Meteo no entrega el clima en palabras sino con un número (código WMO).
# Este diccionario traduce cada código a una descripción; gettext_lazy la muestra en el idioma activo.
DESCRIPCION_CLIMA = {
    0: gettext_lazy("Despejado"),
    1: gettext_lazy("Mayormente despejado"),
    2: gettext_lazy("Parcialmente nublado"),
    3: gettext_lazy("Nublado"),
    45: gettext_lazy("Niebla"),
    48: gettext_lazy("Niebla con escarcha"),
    51: gettext_lazy("Llovizna ligera"),
    53: gettext_lazy("Llovizna moderada"),
    55: gettext_lazy("Llovizna intensa"),
    56: gettext_lazy("Llovizna helada ligera"),
    57: gettext_lazy("Llovizna helada intensa"),
    61: gettext_lazy("Lluvia ligera"),
    63: gettext_lazy("Lluvia moderada"),
    65: gettext_lazy("Lluvia intensa"),
    66: gettext_lazy("Lluvia helada ligera"),
    67: gettext_lazy("Lluvia helada intensa"),
    71: gettext_lazy("Nevada ligera"),
    73: gettext_lazy("Nevada moderada"),
    75: gettext_lazy("Nevada intensa"),
    77: gettext_lazy("Granos de nieve"),
    80: gettext_lazy("Chubascos ligeros"),
    81: gettext_lazy("Chubascos moderados"),
    82: gettext_lazy("Chubascos violentos"),
    85: gettext_lazy("Chubascos de nieve ligeros"),
    86: gettext_lazy("Chubascos de nieve intensos"),
    95: gettext_lazy("Tormenta"),
    96: gettext_lazy("Tormenta con granizo ligero"),
    99: gettext_lazy("Tormenta con granizo intenso"),
}

# Atribución que piden las licencias de los datos (OpenStreetMap usa ODbL; Open-Meteo, CC BY 4.0).
FUENTES = {
    "coordenadas": "Nominatim · © OpenStreetMap contributors (ODbL)",
    "clima": "Open-Meteo.com (CC BY 4.0)",
}


class ErrorServicioExterno(Exception):
    """Error al consultar una API externa. Lleva el mensaje y el código HTTP que conviene responder."""

    def __init__(self, mensaje, codigo_http=502):
        super().__init__(mensaje)
        # Texto que se muestra al usuario o se devuelve en el JSON.
        self.mensaje = mensaje
        # 404: no se encontró la dirección; 502: el servicio falló; 504: el servicio no respondió a tiempo.
        self.codigo_http = codigo_http


# ---------------------------------------------------------------
# Consulta genérica
# ---------------------------------------------------------------


def consultar_json(url, parametros, nombre_servicio):
    """Hace un GET a una API externa y devuelve el JSON de la respuesta convertido a Python."""
    try:
        # params arma la parte ?clave=valor de la dirección; timeout evita esperar para siempre.
        respuesta = requests.get(url, params=parametros, headers=HEADERS, timeout=TIEMPO_ESPERA)
        # Si la API respondió con un código de error (4xx o 5xx), esto lanza una excepción.
        respuesta.raise_for_status()
        # Convierte el texto JSON en listas y diccionarios de Python.
        return respuesta.json()
    except requests.Timeout:
        # 504 Gateway Timeout: el servicio externo no contestó a tiempo.
        raise ErrorServicioExterno(
            gettext("%(servicio)s no respondió a tiempo.") % {"servicio": nombre_servicio},
            codigo_http=504,
        )
    except (requests.RequestException, ValueError) as error:
        # RequestException: sin conexión o error HTTP. ValueError: la respuesta no era JSON.
        # 502 Bad Gateway: el servicio externo falló.
        mensaje = gettext("No se pudo consultar %(servicio)s.") % {"servicio": nombre_servicio}
        # Si el servicio alcanzó a responder, se agrega su código (por ejemplo 429 = demasiadas
        # consultas): ayuda a saber si el problema es nuestro o del servicio externo.
        codigo = getattr(getattr(error, "response", None), "status_code", None)
        if codigo:
            mensaje += f" (HTTP {codigo})"
        raise ErrorServicioExterno(mensaje, codigo_http=502)


# ---------------------------------------------------------------
# Nominatim: dirección -> coordenadas
# ---------------------------------------------------------------


def buscar_coordenadas(ubicacion):
    """Pregunta a Nominatim la latitud y longitud de la dirección de un tinaco."""
    # La clave de la caché sale de la dirección: si alguien la edita, se vuelve a consultar.
    direccion = f"{ubicacion.calle}|{ubicacion.numero}|{ubicacion.comuna}"
    clave = "coordenadas:" + hashlib.md5(direccion.encode()).hexdigest()
    # Si la dirección ya se buscó antes, se devuelve lo guardado sin consultar a Nominatim.
    guardado = cache.get(clave)
    if guardado is not None:
        return guardado

    # Primer intento: búsqueda exacta con calle, número y comuna.
    parametros = {
        "street": f"{ubicacion.numero} {ubicacion.calle}",
        # En Chile, OpenStreetMap registra la comuna como la ciudad de la dirección.
        "city": ubicacion.comuna,
        "country": "Chile",
        # Formato de respuesta: JSON.
        "format": "jsonv2",
        # Solo interesa el resultado más probable.
        "limit": 1,
    }
    resultados = consultar_json(URL_NOMINATIM, parametros, "Nominatim")
    precision = "calle"

    # Si no encontró la calle (por ejemplo, mal escrita), se usa el centro de la comuna.
    if not resultados:
        # Nominatim permite como máximo una consulta por segundo.
        time.sleep(1)
        # Se quita la calle y se busca solo la comuna.
        del parametros["street"]
        resultados = consultar_json(URL_NOMINATIM, parametros, "Nominatim")
        precision = "comuna"

    # Si tampoco encontró la comuna, no hay coordenadas que usar.
    if not resultados:
        raise ErrorServicioExterno(
            gettext("Nominatim no encontró la dirección %(direccion)s.") % {"direccion": ubicacion},
            codigo_http=404,
        )

    # Nominatim devuelve una lista; se toma el primer resultado.
    lugar = resultados[0]
    coordenadas = {
        # Las coordenadas llegan como texto ("-33.42"); se convierten a número.
        "latitud": float(lugar["lat"]),
        "longitud": float(lugar["lon"]),
        # Dirección completa tal como la entiende OpenStreetMap.
        "direccion_encontrada": lugar["display_name"],
        # "calle" si encontró la dirección exacta, "comuna" si es aproximada.
        "precision": precision,
    }
    # Se guarda para las próximas visitas.
    cache.set(clave, coordenadas, CACHE_COORDENADAS)
    return coordenadas


# ---------------------------------------------------------------
# Open-Meteo: coordenadas -> clima
# ---------------------------------------------------------------


def describir_clima(codigo):
    """Traduce un código WMO de Open-Meteo a palabras, en el idioma activo."""
    descripcion = DESCRIPCION_CLIMA.get(codigo)
    # str() hace que el texto diferido (gettext_lazy) se traduzca ahora.
    return str(descripcion) if descripcion is not None else gettext("Sin descripción")


def consultar_clima(latitud, longitud):
    """Pide a Open-Meteo el clima actual y el pronóstico de los próximos días."""
    # Se redondea a 2 decimales (~1 km): tinacos cercanos comparten la misma consulta.
    # La clave incluye el idioma, porque las descripciones del clima se guardan ya traducidas.
    clave = f"clima:{get_language()}:{latitud:.2f}:{longitud:.2f}"
    guardado = cache.get(clave)
    if guardado is not None:
        return guardado

    parametros = {
        "latitude": latitud,
        "longitude": longitud,
        # Variables del momento actual, separadas por coma.
        "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        # Variables resumidas por día.
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_sum,precipitation_probability_max",
        # Las horas vuelven en hora de Chile.
        "timezone": "America/Santiago",
        "forecast_days": DIAS_PRONOSTICO,
    }
    datos = consultar_json(URL_OPEN_METEO, parametros, "Open-Meteo")

    # Se extrae solo lo necesario. Si el JSON no trae lo esperado, falla con KeyError.
    try:
        actual = datos["current"]
        diario = datos["daily"]
        clima = {
            "actual": {
                # La hora llega como texto ("2026-12-03T23:30"); se convierte a fecha y hora.
                "hora": datetime.fromisoformat(actual["time"]),
                "temperatura": actual["temperature_2m"],
                "humedad": actual["relative_humidity_2m"],
                "precipitacion": actual["precipitation"],
                "viento": actual["wind_speed_10m"],
                "descripcion": describir_clima(actual["weather_code"]),
            },
            # Una entrada por día. Open-Meteo entrega listas paralelas: la posición i es el día i.
            "pronostico": [
                {
                    "fecha": date.fromisoformat(diario["time"][i]),
                    "descripcion": describir_clima(diario["weather_code"][i]),
                    "temperatura_maxima": diario["temperature_2m_max"][i],
                    "temperatura_minima": diario["temperature_2m_min"][i],
                    # A veces la API no trae el dato (null); en ese caso se usa 0.
                    "lluvia_mm": diario["precipitation_sum"][i] or 0,
                    "probabilidad_lluvia": diario["precipitation_probability_max"][i] or 0,
                }
                for i in range(len(diario["time"]))
            ],
        }
    except (KeyError, TypeError, ValueError, IndexError):
        raise ErrorServicioExterno(
            gettext("Open-Meteo entregó una respuesta inesperada."), codigo_http=502
        )

    cache.set(clave, clima, CACHE_CLIMA)
    return clima


def generar_alertas(clima):
    """Revisa el pronóstico y devuelve avisos que afectan al agua del tinaco."""
    alertas = []
    pronostico = clima["pronostico"]
    # Si no hay días de pronóstico, no hay nada que revisar.
    if not pronostico:
        return alertas

    # El día más caluroso, el más frío y el de mayor probabilidad de lluvia.
    mas_caluroso = max(pronostico, key=lambda dia: dia["temperatura_maxima"])
    mas_frio = min(pronostico, key=lambda dia: dia["temperatura_minima"])
    mas_lluvioso = max(pronostico, key=lambda dia: dia["probabilidad_lluvia"])

    # MONTH_DAY_FORMAT escribe el día según el idioma: "5 de diciembre" o "December 5".
    if mas_caluroso["temperatura_maxima"] >= TEMPERATURA_CALOR:
        alertas.append(
            gettext(
                "Se esperan %(grados).0f °C el %(dia)s: el calor favorece bacterias y algas "
                "en el agua almacenada. Mantén el tinaco tapado y a la sombra."
            )
            % {
                "grados": mas_caluroso["temperatura_maxima"],
                "dia": date_format(mas_caluroso["fecha"], "MONTH_DAY_FORMAT"),
            }
        )
    if mas_lluvioso["probabilidad_lluvia"] >= PROBABILIDAD_LLUVIA:
        alertas.append(
            gettext(
                "Probabilidad de lluvia de %(probabilidad)s %% el %(dia)s: revisa que la tapa "
                "del tinaco cierre bien para que no entre agua contaminada."
            )
            % {
                "probabilidad": mas_lluvioso["probabilidad_lluvia"],
                "dia": date_format(mas_lluvioso["fecha"], "MONTH_DAY_FORMAT"),
            }
        )
    if mas_frio["temperatura_minima"] <= TEMPERATURA_HELADA:
        alertas.append(
            gettext(
                "Mínima de %(grados).0f °C el %(dia)s: riesgo de helada en el tinaco y las cañerías."
            )
            % {
                "grados": mas_frio["temperatura_minima"],
                "dia": date_format(mas_frio["fecha"], "MONTH_DAY_FORMAT"),
            }
        )
    return alertas


# ---------------------------------------------------------------
# Función que usan las vistas
# ---------------------------------------------------------------


def url_mapa(latitud, longitud):
    """Dirección del mapa de OpenStreetMap centrado en el tinaco, para mostrarlo en un iframe."""
    # Margen alrededor del punto, en grados (unos 500 metros).
    margen = 0.004
    # bbox es el rectángulo visible: oeste, sur, este, norte.
    return (
        "https://www.openstreetmap.org/export/embed.html"
        f"?bbox={longitud - margen},{latitud - margen},{longitud + margen},{latitud + margen}"
        f"&layer=mapnik&marker={latitud},{longitud}"
    )


def clima_de_ubicacion(ubicacion):
    """Integra las dos APIs: dirección -> coordenadas (Nominatim) -> clima (Open-Meteo)."""
    # Paso 1: dónde está el tinaco.
    coordenadas = buscar_coordenadas(ubicacion)
    # Paso 2: qué clima hay en ese punto.
    clima = consultar_clima(coordenadas["latitud"], coordenadas["longitud"])
    # Se arma un solo diccionario con todo lo que necesitan las vistas.
    return {
        "coordenadas": coordenadas,
        "actual": clima["actual"],
        "pronostico": clima["pronostico"],
        "alertas": generar_alertas(clima),
        "fuentes": FUENTES,
    }
