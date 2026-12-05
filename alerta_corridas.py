"""Bot do Telegram que avisa sobre corridas novas em inscricaodecorrida.com.br
nas cidades fixas abaixo. Cada pessoa se cadastra mandando /start ao bot e o
script guarda, por pessoa, quais corridas ja foram enviadas.

Roda de hora em hora (GitHub Actions). Em cada rodada ele:
1. le as mensagens novas enviadas ao bot (/start, /parar);
2. busca as corridas no site;
3. avisa cada pessoa so das corridas que ela ainda nao recebeu,
   pulando as que estao com inscricoes esgotadas.

Instalar: pip install requests beautifulsoup4
Variavel de ambiente: TELEGRAM_TOKEN
"""
import json
import os
import re
import unicodedata

import requests
from bs4 import BeautifulSoup

URL = "https://inscricaodecorrida.com.br"
CIDADES = ["governador valadares", "frei inocencio", "mathias lobato"]
ARQUIVO = "usuarios.json"
TOKEN = os.environ["TELEGRAM_TOKEN"]
API = f"https://api.telegram.org/bot{TOKEN}"

BOAS_VINDAS = (
    "Cadastro feito! Vou te avisar quando surgir corrida com inscrições "
    "abertas em Governador Valadares, Frei Inocêncio e Mathias Lobato.\n\n"
    "Para parar de receber os avisos, envie /parar."
)
AJUDA = "Comandos:\n/start - receber os avisos\n/parar - cancelar o cadastro"


def normaliza(texto):
    # tira acentos e deixa minusculo, para comparar cidades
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
        # sobe ate o maior bloco que ainda contem so este evento (o "cartao")
        bloco = a
        while bloco.parent and len(links_do(bloco.parent)) == 1:
            bloco = bloco.parent
        texto = normaliza(bloco.get_text(" ", strip=True))
        if any(cidade in texto for cidade in CIDADES):
            titulos = [x.get_text(" ", strip=True) for x in bloco.find_all("a", href=href)]
            eventos[href] = max(titulos, key=len, default="") or href
    return eventos


def detalhes(link):
    """Abre a pagina do evento. Devolve None se der erro de rede."""
    try:
        html = requests.get(link, timeout=30).text
    except requests.RequestException:
        return None
    texto = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    linhas = []
    data = re.search(r"Data do evento:\s*([\d/]+)", texto)
    hora = re.search(r"Hora do evento:\s*([\d:]+)", texto)
    if data:
        linhas.append(f"Data: {data.group(1)}")
    if hora:
        linhas.append(f"Hora: {hora.group(1)}")
    esgotado = "INSCRIÇÕES ESGOTADAS" in texto.upper()
    return {"linhas": linhas, "esgotado": esgotado}


def carregar():
    try:
        with open(ARQUIVO) as f:
            estado = json.load(f)
    except FileNotFoundError:
        estado = {}
    estado.setdefault("offset", 0)
    estado.setdefault("usuarios", {})
    return estado


def salvar(estado):
    with open(ARQUIVO, "w") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)


def enviar(chat_id, texto):
    """Devolve 'ok', 'bloqueado' (a pessoa bloqueou o bot) ou 'erro'."""
    try:
        r = requests.post(
            f"{API}/sendMessage",
            data={"chat_id": chat_id, "text": texto},
            timeout=30,
        )
    except requests.RequestException:
        return "erro"
    if r.status_code == 200:
        return "ok"
    if r.status_code == 403:
        return "bloqueado"
    return "erro"


def ler_mensagens(estado):
    r = requests.get(
        f"{API}/getUpdates",
        params={"offset": estado["offset"], "timeout": 0},
        timeout=30,
    )
    for upd in r.json().get("result", []):
        estado["offset"] = upd["update_id"] + 1
        msg = upd.get("message")
        if not msg or "text" not in msg or msg["chat"].get("type") != "private":
            continue
        chat_id = str(msg["chat"]["id"])
        comando = msg["text"].strip().lower().split()[0]
        if comando.startswith("/start"):
            if chat_id in estado["usuarios"]:
                enviar(chat_id, "Você já está cadastrado. Envie /parar para cancelar.")
            else:
                estado["usuarios"][chat_id] = {"enviados": []}
                enviar(chat_id, BOAS_VINDAS)
        elif comando.startswith("/parar"):
            estado["usuarios"].pop(chat_id, None)
            enviar(chat_id, "Cadastro cancelado. Para voltar, envie /start.")
        else:
            enviar(chat_id, AJUDA)


def main():
    estado = carregar()
    ler_mensagens(estado)
    salvar(estado)  # guarda cadastros mesmo se o site falhar

    if estado["usuarios"]:
        for link, titulo in buscar_eventos().items():
            pendentes = [
                u for u, d in estado["usuarios"].items() if link not in d["enviados"]
            ]
            if not pendentes:
                continue
            info = detalhes(link)
            if info is None or info["esgotado"]:
                continue  # tenta de novo na proxima rodada
            mensagem = "\n".join([f"Corrida nova: {titulo}", *info["linhas"], link])
            for usuario in pendentes:
                resultado = enviar(usuario, mensagem)
                if resultado == "ok":
                    estado["usuarios"][usuario]["enviados"].append(link)
                elif resultado == "bloqueado":
                    estado["usuarios"].pop(usuario, None)

    salvar(estado)


if __name__ == "__main__":
    main()
