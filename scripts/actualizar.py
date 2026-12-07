import os
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API_KEY = os.environ.get("LOTERIA_API_KEY")
API_URL = "https://api.loteriasapi.com/api/v1/results/nacional/check"

# Añade aquí todos los números de tu familia, amigos o peña (máximo 50 por petición)
NUMEROS_A_COMPROBAR = [
    "05490", "04074", "45250", "54289", "38454"
]

def actualizar_premios():
    ahora = datetime.now(ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%d %H:%M:%S")
    
    try:
        with open("premios.json", "r", encoding="utf-8") as f:
            datos = json.load(f)
    except FileNotFoundError:
        datos = {"premios": {}}

    if not API_KEY:
        print("Error: No se encontró LOTERIA_API_KEY en los Secrets de GitHub.")
        return

    for i in range(0, len(NUMEROS_A_COMPROBAR), 50):
        lote = NUMEROS_A_COMPROBAR[i:i+50]
        numeros_str = ",".join(lote)
        url = f"{API_URL}?numbers={numeros_str}"

        req = urllib.request.Request(
            url,
            headers={
                "x-api-key": API_KEY,
                "User-Agent": "MiBombo-GitHubAction/1.0"
            }
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                respuesta = json.loads(resp.read().decode("utf-8"))
                data = respuesta.get("data", {})
                extra = data.get("additionalData", {})
                
                estado_lista = extra.get("listStatus", "unavailable")
                datos["actualizado"] = ahora
                datos["estado"] = f"Lista {estado_lista} ({data.get('drawDate', '')})"

                for decimo in extra.get("decimos", []):
                    num = str(decimo.get("number")).zfill(5)
                    premio_centimos = decimo.get("prize", 0)
                    if premio_centimos > 0:
                        datos["premios"][num] = premio_centimos / 100

        except Exception as e:
            print(f"Error consultando Loteria API: {e}")
            datos["actualizado"] = ahora
            datos["estado"] = "Error de conexión (manteniendo últimos datos)"

    with open("premios.json", "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    actualizar_premios()
