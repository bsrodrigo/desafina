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
NOVIDADES = ["Modo Batalha: o sorteio monta os duelos, a música se divide entre vocês e quem vence passa de fase.",
             "Seu celular vira microfone: toque em Entrar com o celular e leia o código. Vale sozinho, cantando junto e na disputa.",
             "Cantar junto agora tem placar: some os pontos de 3, 5 ou 10 músicas, ou sem limite, e feche com pódio.",
             "Disputa: veja quem é o próximo, passe a vez no topo e comece outra com a mesma turma.",
             "No celular dá pra escolher nome, avatar e cor, mudar o seu volume e desligar o microfone.",
             "Menos microfonia com vários microfones ou celulares perto um do outro.",
             "Cada microfone tem o seu volume, que dá pra mudar cantando.",
             "Na pesquisa, toque em várias músicas pra pôr na fila sem sair dela, e desça pra ver mais.",
             "Menos delay, e um botão em Som que mede todos os microfones de uma vez."]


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
