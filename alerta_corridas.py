"""Avisa no Telegram quando aparece corrida nova em inscricaodecorrida.com.br
para as cidades escolhidas. Rode de tempos em tempos (ex.: a cada 3 horas).

Instalar: pip install requests beautifulsoup4
Variáveis de ambiente: TELEGRAM_TOKEN e TELEGRAM_CHAT_ID
"""
import json
import os
import unicodedata

import requests
from bs4 import BeautifulSoup

URL = "https://inscricaodecorrida.com.br"
CIDADES = ["governador valadares", "frei inocencio", "mathias lobato"]
ARQUIVO_VISTOS = "vistos.json"


def normaliza(texto):
    # tira acentos e deixa minúsculo, para comparar cidades
    sem_acento = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    return sem_acento.lower()


def buscar_eventos():
    html = requests.get(URL, timeout=30).text
    soup = BeautifulSoup(html, "html.parser")

    def links_do(no):
        return {
            a["href"] for a in no.find_all("a", href=True) if "/evento/" in a["href"]
        }

    eventos = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/evento/" not in href:
            continue
        # sobe até o maior bloco que ainda contém só este evento (o "cartão")
        bloco = a
        while bloco.parent and len(links_do(bloco.parent)) == 1:
            bloco = bloco.parent
        texto = normaliza(bloco.get_text(" ", strip=True))
        if any(cidade in texto for cidade in CIDADES):
            titulos = [x.get_text(" ", strip=True) for x in bloco.find_all("a", href=href)]
            eventos[href] = max(titulos, key=len, default="") or href
    return eventos


def avisar(mensagem):
    token = os.environ["TELEGRAM_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat_id, "text": mensagem},
        timeout=30,
    )


def main():
    try:
        with open(ARQUIVO_VISTOS) as f:
            vistos = set(json.load(f))
    except FileNotFoundError:
        vistos = set()

    eventos = buscar_eventos()
    for link, titulo in eventos.items():
        if link not in vistos:
            avisar(f"Corrida nova: {titulo}\n{link}")

    with open(ARQUIVO_VISTOS, "w") as f:
        json.dump(sorted(vistos | set(eventos)), f)


if __name__ == "__main__":
    main()
