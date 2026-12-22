import os
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API_KEY = os.environ.get("LOTERIA_API_KEY")

# Feeds públicos que devuelven el listado completo del Sorteo de Navidad (todos los premios)
FEEDS_COMPLETOS = [
    "https://api.elpais.com/ws/LoteriaNavidadPremiados?s=1",
    "https://api-loteria.pabloclementeperez.com/output/LoteriaNavidad.json"
]

# Respaldo opcional en Loteria API para tus décimos personales (si fallan los feeds abiertos el día 22)
API_RESPALDO_URL = "https://api.loteriasapi.com/api/v1/results/nacional/check"
MIS_NUMEROS_RESPALDO = [
    "63092"
]

def limpiar_jsonp(texto):
    texto = texto.strip()
    if "=" in texto and not texto.startswith("{") and not texto.startswith("["):
        texto = texto.split("=", 1)[1].rstrip(";")
    return json.loads(texto)

def extraer_premios_feed(data):
    premios = {}
    if not isinstance(data, dict):
        return premios

    # Formato estándar diccionario {"05490": 400000, ...}
    if "premios" in data and isinstance(data["premios"], dict):
        for k, v in data["premios"].items():
            if str(k).isdigit() and isinstance(v, (int, float)) and v > 0:
                premios[str(k).zfill(5)] = v

    # Formato listado de objetos [{"numero": 5490, "premio": 400000}, ...]
    for clave_lista in ["numeros", "items", "decimos", "resultados"]:
        if clave_lista in data and isinstance(data[clave_lista], list):
            for item in data[clave_lista]:
                num = item.get("numero") or item.get("number")
                premio = item.get("premio") or item.get("prize") or 0
                if num is not None and premio > 0:
                    premios[str(num).zfill(5)] = premio

    return premios

def actualizar_premios():
    ahora_dt = datetime.now(ZoneInfo("Europe/Madrid"))
    ahora_str = ahora_dt.strftime("%Y-%m-%d %H:%M:%S")
    es_dia_sorteo = (ahora_dt.year == 2026 and ahora_dt.month == 12 and ahora_dt.day == 22)

    try:
        with open("premios.json", "r", encoding="utf-8") as f:
            datos = json.load(f)
    except FileNotFoundError:
        datos = {"premios": {}}

    # Antes del 22 de diciembre mantenemos el estado limpio sin mezclar sorteos ordinarios
    if not es_dia_sorteo:
        datos["actualizado"] = ahora_str
        datos["estado"] = "Esperando al sorteo del 22-12-2026"
        datos["premios"] = {}
        with open("premios.json", "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
        print("Aún no es 22 de diciembre. Estado actualizado.")
        return

    premios_encontrados = {}
    fuente_activa = False

    # 1. Intentar descargar el listado completo desde feeds abiertos
    for url in FEEDS_COMPLETOS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (MiBombo-Bot/1.0)"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read().decode("utf-8")
                data = limpiar_jsonp(raw)
                extraidos = extraer_premios_feed(data)
                if extraidos:
                    premios_encontrados.update(extraidos)
                    fuente_activa = True
                    break
        except Exception as e:
            print(f"Aviso en feed {url}: {e}")

    # 2. Respaldo con Loteria API para tus décimos personales si los feeds abiertos no responden
    if API_KEY and MIS_NUMEROS_RESPALDO:
        try:
            numeros_str = ",".join(MIS_NUMEROS_RESPALDO[:50])
            url_api = f"{API_RESPALDO_URL}?numbers={numeros_str}"
            req = urllib.request.Request(
                url_api,
                headers={"x-api-key": API_KEY, "User-Agent": "MiBombo-GitHubAction/1.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                respuesta = json.loads(resp.read().decode("utf-8"))
                data = respuesta.get("data", {})
                extra = data.get("additionalData", {})
                if data.get("drawDate") == "2026-12-22":
                    fuente_activa = True
                    for decimo in extra.get("decimos", []):
                        num = str(decimo.get("number")).zfill(5)
                        premio_centimos = decimo.get("prize", 0)
                        if premio_centimos > 0:
                            premios_encontrados[num] = premio_centimos / 100
        except Exception as e:
            print(f"Aviso en Loteria API respaldo: {e}")

    datos["actualizado"] = ahora_str
    if fuente_activa:
        datos["estado"] = f"En vivo · {len(premios_encontrados)} números premiados"
        if premios_encontrados:
            datos["premios"] = premios_encontrados
    else:
        datos["estado"] = "Sorteo en curso · Esperando resultados oficiales"

    with open("premios.json", "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    actualizar_premios()
