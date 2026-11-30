import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import json
import time

TZ_ARG = timezone(timedelta(hours=-3))

ORIGEN_CBA = ("890", "(CBA) Cordoba Terminal (Córdoba) (Argentina)")
DESTINO_AGR = ("706", "(AGR) Alta Gracia (Córdoba) (Argentina)")

TOKENS = {
    "Grupo Sierras": "C22TQeAa5+RdcozYlvPmspoYUwLXC57L",
    "Grupo Sarmiento": "C22TQeAa5+Twx8DXnrSPl+daVwqCOJxNR3NF5dp+y1E=",
}

def obtener_horarios_empresa(nombre_grupo: str, token: str, ida_a_altagracia: bool, fecha: str, intentos: int = 3) -> list[dict]:
    origen, destino = (ORIGEN_CBA, DESTINO_AGR) if ida_a_altagracia else (DESTINO_AGR, ORIGEN_CBA)

    url = "https://ecommerce.centraldepasajes.com.ar/empresa.aspx"
    params = [
        ("textfield", origen[1]),
        ("IdOrigen", origen[0]),
        ("textfield", destino[1]),
        ("IdDestino", destino[0]),
        ("FechaIda", fecha),
        ("FechaVta", ""),
        ("cantpas", "1"),
        ("Token", token),
    ]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Accept-Language": "es-AR,es;q=0.9",
    }

    for intento in range(1, intentos + 1):
        try:
            with requests.Session() as session:
                resp = session.get(url, params=params, headers=headers, timeout=25)
                resp.raise_for_status()
        except requests.RequestException as e:
            print(f"[{intento}/{intentos}] Error consultando {nombre_grupo} ({fecha}): {e}")
            time.sleep(3)
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        servicios = []

        for card in soup.select("#servicios div.card"):
            salida = card.select_one(".salida .hora")
            llegada = card.select_one(".llegada .hora")
            duracion = card.select_one(".tiempo-viaje")
            empresa_img = card.select_one("img.logoapp")
            tipo = card.select_one(".servicio span")
            asientos = card.select_one(".asientos")

            empresa_nombre = (
                empresa_img.get("title", "").replace("Viaja por ", "").strip()
                if empresa_img
                else nombre_grupo
            )

            servicios.append({
                "sale": salida.get_text(strip=True) if salida else "",
                "llega": llegada.get_text(strip=True) if llegada else "",
                "duracion": duracion.get_text(strip=True) if duracion else "",
                "precio": card.get("data-servicio-valor", ""),
                "empresa": empresa_nombre or nombre_grupo,
                "servicio": tipo.get_text(strip=True) if tipo else "",
                "asientos": asientos.get_text(strip=True) if asientos else "",
            })

        if servicios:
            print(f"OK {nombre_grupo} ({fecha}, ida={ida_a_altagracia}): {len(servicios)} servicios")
            return servicios

        print(f"[{intento}/{intentos}] 0 servicios para {nombre_grupo} ({fecha}, ida={ida_a_altagracia})")
        time.sleep(3)

    return []


def obtener_todos_los_horarios(ida_a_altagracia: bool = True, fecha: str | None = None) -> list[dict]:
    if fecha is None:
        fecha = datetime.now(TZ_ARG).strftime("%d/%m/%Y")

    resultados = []
    for nombre, token in TOKENS.items():
        resultados.extend(obtener_horarios_empresa(nombre, token, ida_a_altagracia, fecha))
        time.sleep(2)  # Pausa para evitar bloqueos del servidor

    vistos = set()
    unicos = []
    for s in sorted(resultados, key=lambda x: x["sale"]):
        clave = (s["sale"], s["llega"], s["empresa"])
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(s)

    return unicos

def proximos_colectivos(ida_a_altagracia: bool = True, cantidad: int = 8) -> tuple[str, list[dict]]:
    ahora_dt = datetime.now(TZ_ARG)
    hoy_str = ahora_dt.strftime("%d/%m/%Y")
    hora_actual = ahora_dt.strftime("%H:%M")

    todos = obtener_todos_los_horarios(ida_a_altagracia=ida_a_altagracia, fecha=hoy_str)
    proximos = [s for s in todos if s["sale"] >= hora_actual]

    # Si ya no salen más hoy, trae los primeros de mañana
    if not proximos:
        manana_str = (ahora_dt + timedelta(days=1)).strftime("%d/%m/%Y")
        proximos = obtener_todos_los_horarios(ida_a_altagracia=ida_a_altagracia, fecha=manana_str)
        return manana_str, proximos[:cantidad]

    return hoy_str, proximos[:cantidad]


def generar_json(archivo: str = "horarios.json"):
    ahora = datetime.now(TZ_ARG)
    hoy = ahora.strftime("%d/%m/%Y")
    manana = (ahora + timedelta(days=1)).strftime("%d/%m/%Y")

    datos = {
        "actualizado": ahora.isoformat(),
        "fechas": {
            hoy: {
                "cba_agr": obtener_todos_los_horarios(True, hoy),
                "agr_cba": obtener_todos_los_horarios(False, hoy),
            },
            manana: {
                "cba_agr": obtener_todos_los_horarios(True, manana),
                "agr_cba": obtener_todos_los_horarios(False, manana),
            },
        },
    }

    with open(archivo, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    generar_json()


#if __name__ == "__main__":
#    for ida, titulo in [(True, "Córdoba -> Alta Gracia"), (False, "Alta Gracia -> Córdoba")]:
#        fecha, lista = proximos_colectivos(ida_a_altagracia=ida)
#        print(f"\n=== Próximos {titulo} ({fecha}) ===")
#        for s in lista:
#            print(f"🚌 {s['sale']} -> {s['llega']} ({s['duracion']}) | ${s['precio']} | {s['empresa']} - {s['servicio']}")

