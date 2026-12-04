"""
Pruebas de la integración con las APIs externas (Nominatim y Open-Meteo).

Las pruebas no se conectan a internet: con mock se reemplaza requests.get por una
función falsa que devuelve respuestas preparadas. Así se prueba cómo el sistema
procesa los datos y los errores, sin depender de que los servicios estén en línea.
Se ejecutan con:  python manage.py test Agua
"""

# date permite comparar las fechas del pronóstico.
from datetime import date

# Decimal se usa para crear una medición en memoria con su pH.
from decimal import Decimal

# mock reemplaza funciones reales por funciones falsas durante una prueba.
from unittest import mock

# requests se importa para simular sus errores (por ejemplo, Timeout).
import requests

# cache se limpia antes de cada prueba para que una no use datos guardados por otra.
from django.core.cache import cache

# SimpleTestCase sirve para pruebas que no usan la base de datos.
from django.test import SimpleTestCase

# translation.override activa un idioma solo dentro de un bloque with.
from django.utils import translation

from .models import Medicion, Rol, Ubicacion, clasificar_ph
from .servicios_externos import (
    ErrorServicioExterno,
    buscar_coordenadas,
    clima_de_ubicacion,
    consultar_clima,
    describir_clima,
    generar_alertas,
)

# Respuesta de ejemplo de Nominatim (recortada a los campos que se usan).
RESPUESTA_NOMINATIM = [
    {
        "lat": "-33.4212774",
        "lon": "-70.6089784",
        "display_name": "Avenida Providencia, Providencia, Región Metropolitana de Santiago, Chile",
    }
]

# Respuesta de ejemplo de Open-Meteo con 3 días de pronóstico.
RESPUESTA_OPEN_METEO = {
    "current": {
        "time": "2026-12-03T23:30",
        "temperature_2m": 19.2,
        "relative_humidity_2m": 45,
        "precipitation": 0.0,
        "weather_code": 1,
        "wind_speed_10m": 7.4,
    },
    "daily": {
        "time": ["2026-12-04", "2026-12-05", "2026-12-06"],
        "weather_code": [0, 61, 3],
        "temperature_2m_max": [31.5, 24.0, 26.1],
        "temperature_2m_min": [14.0, 12.3, -1.0],
        "precipitation_sum": [0.0, 8.2, None],
        "precipitation_probability_max": [5, 80, None],
    },
}


def respuesta_falsa(datos):
    """Arma un objeto que se comporta como la respuesta de requests.get."""
    respuesta = mock.Mock()
    # .json() devuelve los datos preparados.
    respuesta.json.return_value = datos
    # .raise_for_status() no hace nada: simula un 200 OK.
    respuesta.raise_for_status.return_value = None
    return respuesta


def ubicacion_de_prueba(calle="Avenida Providencia"):
    """Una dirección en memoria; no se guarda en la base de datos."""
    return Ubicacion(
        region="Metropolitana", ciudad="Santiago", comuna="Providencia", calle=calle, numero=1250
    )


class NominatimTests(SimpleTestCase):
    """Pruebas de la conversión de dirección a coordenadas."""

    def setUp(self):
        cache.clear()

    @mock.patch("Agua.servicios_externos.requests.get")
    def test_convierte_la_direccion_en_coordenadas(self, get_falso):
        get_falso.return_value = respuesta_falsa(RESPUESTA_NOMINATIM)

        coordenadas = buscar_coordenadas(ubicacion_de_prueba())

        # Las coordenadas llegan como texto y deben quedar como número.
        self.assertEqual(coordenadas["latitud"], -33.4212774)
        self.assertEqual(coordenadas["longitud"], -70.6089784)
        self.assertEqual(coordenadas["precision"], "calle")
        # Se revisa qué se le envió a Nominatim: parámetros y User-Agent obligatorio.
        argumentos = get_falso.call_args.kwargs
        self.assertEqual(argumentos["params"]["street"], "1250 Avenida Providencia")
        self.assertEqual(argumentos["params"]["city"], "Providencia")
        self.assertEqual(argumentos["params"]["country"], "Chile")
        self.assertIn("AquaVida", argumentos["headers"]["User-Agent"])

    @mock.patch("Agua.servicios_externos.time.sleep")
    @mock.patch("Agua.servicios_externos.requests.get")
    def test_si_no_encuentra_la_calle_usa_la_comuna(self, get_falso, sleep_falso):
        # Primera consulta sin resultados, segunda con resultado.
        get_falso.side_effect = [respuesta_falsa([]), respuesta_falsa(RESPUESTA_NOMINATIM)]

        coordenadas = buscar_coordenadas(ubicacion_de_prueba(calle="Calle Inventada"))

        self.assertEqual(coordenadas["precision"], "comuna")
        # La segunda consulta ya no lleva la calle.
        self.assertNotIn("street", get_falso.call_args.kwargs["params"])
        # Se esperó un segundo entre consultas, como pide Nominatim.
        sleep_falso.assert_called_once_with(1)

    @mock.patch("Agua.servicios_externos.time.sleep")
    @mock.patch("Agua.servicios_externos.requests.get")
    def test_direccion_inexistente_responde_404(self, get_falso, sleep_falso):
        get_falso.return_value = respuesta_falsa([])

        with self.assertRaises(ErrorServicioExterno) as contexto:
            buscar_coordenadas(ubicacion_de_prueba())
        self.assertEqual(contexto.exception.codigo_http, 404)

    @mock.patch("Agua.servicios_externos.requests.get")
    def test_la_segunda_busqueda_usa_la_cache(self, get_falso):
        get_falso.return_value = respuesta_falsa(RESPUESTA_NOMINATIM)

        buscar_coordenadas(ubicacion_de_prueba())
        buscar_coordenadas(ubicacion_de_prueba())

        # Solo se consultó a Nominatim una vez; la segunda vino de la caché.
        self.assertEqual(get_falso.call_count, 1)


class OpenMeteoTests(SimpleTestCase):
    """Pruebas de la consulta del clima."""

    def setUp(self):
        cache.clear()

    @mock.patch("Agua.servicios_externos.requests.get")
    def test_convierte_la_respuesta(self, get_falso):
        get_falso.return_value = respuesta_falsa(RESPUESTA_OPEN_METEO)

        clima = consultar_clima(-33.42, -70.60)

        self.assertEqual(clima["actual"]["temperatura"], 19.2)
        # El código WMO 1 se traduce a palabras.
        self.assertEqual(clima["actual"]["descripcion"], "Mayormente despejado")
        self.assertEqual(len(clima["pronostico"]), 3)
        self.assertEqual(clima["pronostico"][1]["fecha"], date(2026, 12, 5))
        self.assertEqual(clima["pronostico"][1]["descripcion"], "Lluvia ligera")
        # Los valores null de la API se convierten en 0.
        self.assertEqual(clima["pronostico"][2]["lluvia_mm"], 0)
        self.assertEqual(clima["pronostico"][2]["probabilidad_lluvia"], 0)

    @mock.patch("Agua.servicios_externos.requests.get")
    def test_timeout_responde_504(self, get_falso):
        get_falso.side_effect = requests.Timeout()

        with self.assertRaises(ErrorServicioExterno) as contexto:
            consultar_clima(-33.42, -70.60)
        self.assertEqual(contexto.exception.codigo_http, 504)

    @mock.patch("Agua.servicios_externos.requests.get")
    def test_sin_conexion_responde_502(self, get_falso):
        get_falso.side_effect = requests.ConnectionError()

        with self.assertRaises(ErrorServicioExterno) as contexto:
            consultar_clima(-33.42, -70.60)
        self.assertEqual(contexto.exception.codigo_http, 502)

    @mock.patch("Agua.servicios_externos.requests.get")
    def test_respuesta_incompleta_responde_502(self, get_falso):
        # JSON sin la sección "daily".
        get_falso.return_value = respuesta_falsa({"current": RESPUESTA_OPEN_METEO["current"]})

        with self.assertRaises(ErrorServicioExterno) as contexto:
            consultar_clima(-33.42, -70.60)
        self.assertEqual(contexto.exception.codigo_http, 502)


class IntegracionTests(SimpleTestCase):
    """Pruebas del flujo completo y de las alertas."""

    def setUp(self):
        cache.clear()

    def test_alertas_de_calor_lluvia_y_helada(self):
        clima = {
            "pronostico": [
                {"fecha": date(2026, 12, 4), "temperatura_maxima": 31.5,
                 "temperatura_minima": 14.0, "probabilidad_lluvia": 5},
                {"fecha": date(2026, 12, 5), "temperatura_maxima": 24.0,
                 "temperatura_minima": -1.0, "probabilidad_lluvia": 80},
            ]
        }

        alertas = generar_alertas(clima)

        self.assertEqual(len(alertas), 3)
        # La fecha se escribe al estilo del idioma activo (español por defecto).
        self.assertIn("32 °C el 4 de diciembre", alertas[0])
        self.assertIn("80 %", alertas[1])
        self.assertIn("helada", alertas[2])

    def test_sin_condiciones_extremas_no_hay_alertas(self):
        clima = {
            "pronostico": [
                {"fecha": date(2026, 12, 4), "temperatura_maxima": 22.0,
                 "temperatura_minima": 10.0, "probabilidad_lluvia": 10},
            ]
        }
        self.assertEqual(generar_alertas(clima), [])

    @mock.patch("Agua.servicios_externos.requests.get")
    def test_flujo_completo_nominatim_y_open_meteo(self, get_falso):
        # Primero responde Nominatim y después Open-Meteo.
        get_falso.side_effect = [
            respuesta_falsa(RESPUESTA_NOMINATIM),
            respuesta_falsa(RESPUESTA_OPEN_METEO),
        ]

        resultado = clima_de_ubicacion(ubicacion_de_prueba())

        # Open-Meteo recibió las coordenadas que entregó Nominatim.
        parametros_clima = get_falso.call_args.kwargs["params"]
        self.assertEqual(parametros_clima["latitude"], -33.4212774)
        self.assertEqual(parametros_clima["longitude"], -70.6089784)
        # El resultado junta todo lo que usan las vistas.
        self.assertEqual(
            set(resultado), {"coordenadas", "actual", "pronostico", "alertas", "fuentes"}
        )


class TraduccionTests(SimpleTestCase):
    """Los textos que arma el código cambian con el idioma activo (español o inglés)."""

    def test_estado_del_agua_en_cada_idioma(self):
        with translation.override("es"):
            self.assertEqual(clasificar_ph(5), "No bebible (ácida)")
        with translation.override("en"):
            self.assertEqual(clasificar_ph(5), "Not drinkable (acidic)")
            self.assertEqual(clasificar_ph(7), "Drinkable")

    def test_es_bebible_no_depende_del_idioma(self):
        # es_bebible compara el número de pH, no el texto traducido.
        medicion = Medicion(ph_medicion=Decimal("7.00"))
        with translation.override("en"):
            self.assertTrue(medicion.es_bebible())
        with translation.override("es"):
            self.assertTrue(medicion.es_bebible())

    def test_nombre_del_rol_traducido(self):
        with translation.override("en"):
            self.assertEqual(str(Rol(rol="Administrador")), "Administrator")
            # Un rol desconocido se muestra tal como está en la base.
            self.assertEqual(str(Rol(rol="Otro")), "Otro")

    def test_clima_y_alertas_en_ingles(self):
        clima = {
            "pronostico": [
                {"fecha": date(2026, 12, 5), "temperatura_maxima": 24.0,
                 "temperatura_minima": 12.0, "probabilidad_lluvia": 80},
            ]
        }
        with translation.override("en"):
            self.assertEqual(describir_clima(61), "Slight rain")
            alertas = generar_alertas(clima)
        self.assertEqual(len(alertas), 1)
        self.assertIn("80% chance of rain on December 5", alertas[0])
