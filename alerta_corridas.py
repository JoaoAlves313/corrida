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
    eventos = {}
    for a in soup.find_all("a", href=True):
        if "/evento/" not in a["href"]:
            continue
        # sobe alguns níveis para pegar o texto do "cartão" do evento
        bloco = a
        for _ in range(3):
            if bloco.parent:
                bloco = bloco.parent
        texto = normaliza(bloco.get_text(" ", strip=True))
        if any(cidade in texto for cidade in CIDADES):
            titulo = a.get_text(" ", strip=True) or a["href"]
            eventos[a["href"]] = titulo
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
