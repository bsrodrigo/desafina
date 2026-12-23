"""Abre o Desafina: python -m desafina"""
import asyncio
import importlib
import os
import socket
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

PORTA = int(os.environ.get("DESAFINA_PORTA", "4747"))
URL = f"http://127.0.0.1:{PORTA}/"


def abrir_janela():
    """Janela propria do Chrome ou do Edge (sem barra de endereco); sem eles, o navegador padrao."""
    if os.environ.get("DESAFINA_SEM_JANELA"):
        return
    for qual in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
        for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            c = Path(os.environ.get(base, "")) / qual
            if os.environ.get(base) and c.exists():
                subprocess.Popen([str(c), f"--app={URL}"])
                return
    webbrowser.open(URL)


def codigo():
    """Muda quando algum arquivo do programa muda."""
    aqui = Path(__file__).parent
    return str(max(a.stat().st_mtime_ns for a in [*aqui.glob("*.py"), *(aqui / "ui").glob("*")]))


def trocar_antigo(sempre=False):
    """Se o Desafina aberto e de antes de uma atualizacao, fecha ele. Devolve True se fechou."""
    try:
        with urllib.request.urlopen(URL + "api/codigo", timeout=2) as r:
            if r.read().decode() == codigo() and not sempre:
                return False
        pedido = urllib.request.Request(URL + "api/sair", b"{}", {"Origin": URL.rstrip("/")})
        urllib.request.urlopen(pedido, timeout=5).close()
    except OSError:
        return False
    for _ in range(50):
        time.sleep(0.2)
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", PORTA)):
                return True
    return False


def ja_aberto():
    try:
        return b"Desafina" in urllib.request.urlopen(URL, timeout=2).read(4000)
    except OSError:
        return False


async def rodar():
    from aiohttp import web
    from . import audio, som
    from .servidor import criar
    os.environ.setdefault("SD_ENABLE_ASIO", "1")  # antes do import: liga o ASIO do sounddevice
    sd = await asyncio.get_running_loop().run_in_executor(audio.FIO, importlib.import_module, "sounddevice")
    dados = Path(os.environ.get("DESAFINA_DADOS") or Path(__file__).parents[1] / "dados")
    dados.mkdir(parents=True, exist_ok=True)
    os.environ["DESAFINA_CELULARES"] = str(dados)       # os processos do som leem ali quais celulares estao ligados
    sd = som.embrulhar(sd)
    site = criar(sd, dados, codigo())
    corredor = web.AppRunner(site, access_log=None, shutdown_timeout=1)
    await corredor.setup()
    await web.TCPSite(corredor, "127.0.0.1", PORTA).start()
    print(f"Desafina aberto em {URL}\nDeixe esta janela aberta enquanto usa. Fechou o Desafina, ela fecha junto.")
    if "--atualizado" in sys.argv:      # a janela que ja estava aberta volta sozinha; so abre outra se ela nao voltar
        async def esperar_janela():
            await asyncio.sleep(10)
            if not site["app"].viu_janela:
                abrir_janela()
        espera = asyncio.create_task(esperar_janela())
    else:
        espera = None
        abrir_janela()
    try:
        await site["app"].ate_sair()
    finally:
        if espera:
            espera.cancel()
        await corredor.cleanup()


def main():
    if "--fechar" in sys.argv:          # o instalador pede antes de trocar os arquivos
        trocar_antigo(True)
        return
    try:
        abrir()
    except (Exception, SystemExit) as e:
        if sys.stdout is not None or not e.args or e.args[0] in (0, None):
            raise
        # aberto pelo atalho nao ha janela preta para mostrar o motivo
        aviso = Path(os.environ.get("DESAFINA_DADOS") or Path(__file__).parents[1] / "dados") / "erros.log"
        aviso.parent.mkdir(parents=True, exist_ok=True)
        with open(aviso, "a", encoding="utf-8") as f:
            f.write(time.strftime("%d/%m %H:%M:%S ao abrir\n") + traceback.format_exc() + "\n")
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f"Não consegui abrir o Desafina.\n\n{e}\n\nO detalhe está em {aviso}", "Desafina", 0x10)


def abrir():
    with socket.socket() as s:
        ocupada = s.connect_ex(("127.0.0.1", PORTA)) == 0
    if ocupada and not trocar_antigo():
        if ja_aberto():
            abrir_janela()
            return
        sys.exit(f"A porta {PORTA} já está em uso por outro programa.")
    try:
        asyncio.run(rodar())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
