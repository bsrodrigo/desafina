"""Avisa quando sai versao nova no GitHub e, no app instalado, baixa e troca sozinho quando a pessoa pede."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from . import VERSAO

RAIZ = Path(__file__).parents[1]
FONTE = os.environ.get("DESAFINA_FONTE", "https://api.github.com/repos/bsrodrigo/desafina/releases/latest")     # outra fonte so nos testes
DE_ONDE = "https://github.com/bsrodrigo/desafina/" if "DESAFINA_FONTE" not in os.environ else FONTE.rsplit("/", 1)[0]
PAGINA = "https://desafina.vercel.app"
# o que a pessoa ve na primeira vez que abre esta versao
NOVIDADES = ["Modos novos: Rankeado em Dupla, e Batalha em Grupo com até 6 pessoas na mesma música.",
             "Microfone do celular mais firme: falha bem menos quando o Wi-Fi oscila.",
             "Tudo cabe na tela, até no notebook, e tem botão de zoom no alto.",
             "Nova competição e Histórico em todos os modos, sempre à vista no alto da tela.",
             "Os microfones ligados ficam no canto de baixo, com a luz de quem está falando. Quem entra pelo celular já entra na brincadeira.",
             "A versão rápida já vem com a letra oficial, e fica pronta de vez antes das músicas novas da fila."]


def numeros(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])


def instalado():
    """Veio do instalador (e nao de uma pasta com o codigo)?"""
    return os.name == "nt" and (RAIZ / "Desinstalar.exe").exists() and Path(sys.executable).parent == RAIZ / "python"


def limpar():
    """Apaga o que sobrou da troca de versao: a pasta antiga as vezes ainda estava em uso na hora."""
    if instalado():
        time.sleep(15)
        shutil.rmtree(RAIZ / "python.velho", ignore_errors=True)
        for a in Path(tempfile.gettempdir()).glob("Desafina-[0-9]*.exe"):
            try:
                a.unlink()
            except OSError:
                pass


def consultar():
    """A versao publicada, se for mais nova que esta. Senao, None."""
    pedido = urllib.request.Request(FONTE, headers={"User-Agent": f"Desafina/{VERSAO}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(pedido, timeout=20) as r:
        d = json.load(r)
    if numeros(d.get("tag_name")) <= numeros(VERSAO):
        return None
    arq = next((a for a in d.get("assets") or [] if a.get("name") == "Desafina-Instalador.exe"), None)
    if not arq or not arq["browser_download_url"].startswith(DE_ONDE):
        return None                 # a versao foi criada, mas o instalador ainda nao subiu
    itens = [m[1].strip()[:200] for m in re.finditer(r"^\s*[-*]\s+(.+)$", d.get("body") or "", re.M)][:8]
    sha = (arq.get("digest") or "").removeprefix("sha256:")
    return dict(versao=d["tag_name"].lstrip("v"), itens=itens, url=arq["browser_download_url"], tamanho=arq["size"], sha=sha)


def baixar(nova, avisar):
    """Baixa o instalador e confere se veio inteiro e igual ao publicado."""
    destino = Path(tempfile.gettempdir()) / f"Desafina-{re.sub(r'[^0-9.]', '', nova['versao'])}.exe"
    h, lido = hashlib.sha256(), 0
    with urllib.request.urlopen(nova["url"], timeout=60) as r, open(destino, "wb") as f:
        while pedaco := r.read(1 << 18):
            f.write(pedaco)
            h.update(pedaco)
            lido += len(pedaco)
            avisar(min(1.0, lido / nova["tamanho"]))
    if h.hexdigest() != nova["sha"]:
        destino.unlink()
        raise RuntimeError("O arquivo da atualização veio diferente do publicado. Tente de novo.")
    return destino


def instalar(arq):
    """O instalador fecha este programa, troca os arquivos e abre a versao nova."""
    subprocess.Popen([str(arq), "/S", "/ABRIR"], close_fds=True, creationflags=0x00000008 | 0x00000200)   # solto deste processo
