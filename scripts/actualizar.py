import os
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API_KEY = os.environ.get("LOTERIA_API_KEY")

FEEDS_COMPLETOS = [
    "https://api.elpais.com/ws/LoteriaNavidadPremiados?s=1",
    "https://api-loteria.pabloclementeperez.com/output/LoteriaNavidad.json"
]

API_RESPALDO_URL = "https://api.loteriasapi.com/api/v1/results/nacional/check"
MIS_NUMEROS_RESPALDO = [
    "63092"
]

def limpiar_jsonp(texto):
    texto = texto.strip()
    if texto.startswith("{") or texto.startswith("["):
        return json.loads(texto)
    # Formato var = {...};
    if "=" in texto:
        texto = texto.split("=", 1)[1].strip().rstrip(";")
    # Formato callback({...});
    elif "(" in texto and texto.endswith(");"):
        texto = texto.split("(", 1)[1][:-2].strip()
    return json.loads(texto)

def extraer_premios_feed(data):
    premios = {}

    # 1. Si el JSON raíz es directamente una lista
    if isinstance(data, list):
        listas = [data]
    elif isinstance(data, dict):
        # 2. Diccionario {"premios": {"05490": 400000, ...}}
        if "premios" in data and isinstance(data["premios"], dict):
            for k, v in data["premios"].items():
                try:
                    valor = float(v)
                    if str(k).isdigit() and valor > 0:
                        premios[str(k).zfill(5)] = valor
                except (ValueError, TypeError):
                    continue

        # 3. Diccionario plano en la raíz {"05490": 400000, ...}
        for k, v in data.items():
            if str(k).isdigit() and len(str(k)) <= 5:
                try:
                    valor = float(v)
                    if valor > 0:
                        premios[str(k).zfill(5)] = valor
                except (ValueError, TypeError):
                    continue

        # 4. Listas dentro de claves conocidas
        listas = [
            data[clave] for clave in ("numeros", "items", "decimos", "resultados")
            if clave in data and isinstance(data[clave], list)
        ]
    else:
        return premios

    for lista in listas:
        for item in lista:
            if not isinstance(item, dict):
                continue
            num = item.get("numero") if item.get("numero") is not None else item.get("number")
            premio_raw = item.get("premio") if item.get("premio") is not None else item.get("prize")
            try:
                premio = float(premio_raw) if premio_raw is not None else 0
            except (ValueError, TypeError):
                premio = 0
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
                raw = resp.read().decode("utf-8", errors="replace")
                data = limpiar_jsonp(raw)
                extraidos = extraer_premios_feed(data)
                if extraidos:
                    # El País devuelve premios al billete/serie (200€), dividimos entre 10 para pasarlo al décimo (20€)
                    if "elpais.com" in url:
                        extraidos = {k: v / 10 for k, v in extraidos.items()}
                    premios_encontrados.update(extraidos)
                    fuente_activa = True
                    print(f"OK {url}: {len(extraidos)} premios extraídos")
                    break
                else:
                    claves = list(data.keys()) if isinstance(data, dict) else type(data).__name__
                    print(f"Sin premios en {url}. Claves/tipo: {claves}")
        except Exception as e:
            print(f"Aviso en feed {url}: {e}")

    # 2. Respaldo con Loteria API solo si fallan los feeds abiertos
    if not fuente_activa and API_KEY and MIS_NUMEROS_RESPALDO:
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


