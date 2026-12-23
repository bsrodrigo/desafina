"""Desafina: karaoke com nota, no proprio PC."""
import os
import sys
from pathlib import Path

VERSAO = "0.15.7"
# o app instalado abre sem a janela preta (pythonw). Os processos dele usam o python comum, com a janela escondida:
# assim o ffmpeg e outros que eles chamam tambem nao piscam na tela
_comum = Path(sys.executable).with_name("python.exe")
PYTHON = str(_comum) if Path(sys.executable).name.lower() == "pythonw.exe" and _comum.exists() else sys.executable
ESCONDIDO = 0x08000000 if os.name == "nt" else 0        # CREATE_NO_WINDOW
