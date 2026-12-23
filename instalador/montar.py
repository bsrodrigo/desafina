"""Monta o instalador do Windows em qualquer sistema: python instalador/montar.py <python-win.tar.gz> <pasta de trabalho>

Precisa do makensis e do pip. O Python vem de github.com/astral-sh/python-build-standalone (install_only_stripped, x86_64 windows).
"""
import ast
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

AQUI = Path(__file__).parent
RAIZ = AQUI.parent
PACOTES = ["sounddevice>=0.5", "pycaw>=20251023", "numpy", "scipy", "soundfile", "aiohttp", "onnxruntime-directml",
           "imageio-ffmpeg", "yt-dlp[default]", "deno", "cryptography", "pyOpenSSL", "google-crc32c", "pyee", "segno"]
FORA = re.compile(r"^(sympy|mpmath|pip)-")         # o onnxruntime so usa os dois primeiros em ferramentas de conversao


def pip(*a):
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--only-binary=:all:", "--platform", "win_amd64",
                    "--python-version", "3.13", *a], check=True)


def conferir(codigo, sp, lib):
    """Tudo o que o programa importa tem de estar no instalador."""
    tem = {re.split(r"[.]", x.name)[0] for pasta in (sp, lib) for x in pasta.iterdir()} | set(sys.stdlib_module_names)
    falta = set()
    for f in codigo.rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            nomes = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and not n.level else []
            falta |= {x.split(".")[0] for x in nomes if x} - tem - {"desafina"}
    if falta:
        sys.exit(f"Faltam no instalador: {', '.join(sorted(falta))}")


def main():
    python, obra = Path(sys.argv[1]), Path(sys.argv[2])
    pac, app = obra / "pac", obra / "app"
    lista = pac / "lista.txt"                       # mudou a lista de pacotes, baixa tudo de novo
    if not lista.exists() or lista.read_text() != str(PACOTES):
        shutil.rmtree(pac, ignore_errors=True)
        pip("-d", str(pac), *PACOTES)
        pip("--no-deps", "-d", str(pac), "swift-f0")
        lista.write_text(str(PACOTES))
    shutil.rmtree(app, ignore_errors=True)
    app.mkdir(parents=True)
    with tarfile.open(python) as t:
        t.extractall(app, filter="data")
    py, sp = app / "python", app / "python/Lib/site-packages"
    for nome in ("include", "libs", "tcl", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/ensurepip", "Lib/test"):
        shutil.rmtree(py / nome, ignore_errors=True)
    for a in [*py.glob("DLLs/tcl*"), *py.glob("DLLs/tk*"), *py.glob("DLLs/_tkinter*"), *py.rglob("*.pdb")]:
        a.unlink()
    for w in sorted(pac.glob("*.whl")):
        if FORA.match(w.name):
            continue
        with zipfile.ZipFile(w) as z:
            for n in z.namelist():
                if n.endswith("/"):
                    continue
                m = re.match(r"[^/]+\.data/(purelib|platlib|scripts|data)/(.+)", n)
                destino = sp / n if not m else {"purelib": sp, "platlib": sp, "scripts": py / "Scripts", "data": py}[m[1]] / m[2]
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(z.read(n))
    for pasta in ("numpy", "scipy"):
        for t in list((sp / pasta).rglob("tests")):
            shutil.rmtree(t, ignore_errors=True)
    shutil.copytree(RAIZ / "desafina", app / "desafina", ignore=shutil.ignore_patterns("__pycache__"))
    conferir(app / "desafina", sp, py / "Lib")
    versao = re.search(r'VERSAO = "([^"]+)"', (RAIZ / "desafina/__init__.py").read_text(encoding="utf-8"))[1]
    saida = obra / "Desafina-Instalador.exe"
    tam = sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) // 1024
    subprocess.run(["makensis", "-V2", "-INPUTCHARSET", "UTF8", f"-DVERSAO={versao}", f"-DQUATRO={'.'.join((versao.split('.') + ['0'] * 4)[:4])}", f"-DAPP={app.resolve()}", f"-DSAIDA={saida.resolve()}",
                    f"-DTAMANHO={tam}", f"-DICONE={(AQUI / 'desafina.ico').resolve()}", str(AQUI / "desafina.nsi")], check=True)
    print(saida, saida.stat().st_size // 2 ** 20, "MB, instalado", tam // 1024, "MB")


if __name__ == "__main__":
    main()
