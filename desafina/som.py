"""O sounddevice com os celulares na lista de microfones: o resto do programa nao precisa saber a diferenca."""
import json
import os
import socket
import struct
import threading
import time
from pathlib import Path

import numpy as np

PRIMEIRO = 9000          # numeros de aparelho daqui para cima sao celulares


class Som:
    def __init__(self, sd, dados):
        self._sd, self._arq, self._lido = sd, Path(dados) / "celulares.json", (0, {})

    def __getattr__(self, nome):
        return getattr(self._sd, nome)

    def _celulares(self):
        try:
            m = self._arq.stat().st_mtime_ns
            if m != self._lido[0]:
                self._lido = m, json.loads(self._arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        return self._lido[1]

    def _achar(self, d):
        for c in self._celulares().get("lista", []):
            if c["n"] == d - PRIMEIRO:
                return c
        raise self._sd.PortAudioError("Esse celular saiu.")

    @staticmethod
    def da_rede(d):
        """Este aparelho e um celular?"""
        return isinstance(d, (int, np.integer)) and d >= PRIMEIRO

    def query_devices(self, d=None, *a):
        if not self.da_rede(d):
            return self._sd.query_devices(d, *a) if a else self._sd.query_devices(d)
        c = self._achar(d)
        return dict(name=c["mic"], max_input_channels=1, max_output_channels=0, default_samplerate=float(c["taxa"]))

    def query_hostapis(self, *a):
        apis = self._sd.query_hostapis(*a)
        if a:
            return apis
        extra = [PRIMEIRO + c["n"] for c in self._celulares().get("lista", [])]
        return tuple(dict(x, devices=[*x["devices"], *extra]) if "WASAPI" in x["name"] else x for x in apis)

    def InputStream(self, device=None, **o):
        if not self.da_rede(device):
            return self._sd.InputStream(device=device, **o)
        c = self._achar(device)
        if int(o["samplerate"]) != c["taxa"]:
            raise self._sd.PortAudioError("Invalid sample rate")
        return Fio(self._celulares()["porta"], c, o["callback"], o.get("dtype") or "float32")


class Fio:
    """O som de um celular, vindo do processo que fala com ele. Tem a cara de um InputStream."""
    latency = 0.06          # chute de quem ainda nao foi medido: o celular e o Wi-Fi

    def __init__(self, porta, celular, ouvir, tipo):
        self.id, self.ouvir, self.tipo, self.ligado = celular["id"].encode("ascii"), ouvir, tipo, False
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 18)
        self.s.bind(("127.0.0.1", 0))
        self.s.settimeout(0.25)
        self.porta = ("127.0.0.1", porta)

    def start(self):
        self.ligado = True
        self.fio = threading.Thread(target=self._receber, daemon=True)
        self.fio.start()

    def _receber(self):
        pediu, seguinte = 0.0, None
        while self.ligado:
            if time.monotonic() - pediu > 0.4:
                pediu = time.monotonic()
                try:
                    self.s.sendto(self.id, self.porta)
                except OSError:
                    pass
            try:
                d = self.s.recv(4096)
            except (TimeoutError, ConnectionResetError):
                continue                    # no Windows, o segundo so quer dizer que o outro lado ainda nao abriu
            except OSError:
                return
            n, x = struct.unpack_from("<I", d)[0], np.frombuffer(d, "<i2", offset=4)
            if seguinte is not None and n < seguinte and seguinte - n < 500:
                continue                    # chegou depois da hora
            falta = 0 if seguinte is None else n - seguinte
            for _ in range(falta if 0 < falta < 40 else 0):         # pacote perdido: silencio no lugar, para o tempo nao andar
                self._entregar(np.zeros_like(x))
            seguinte = n + 1
            self._entregar(x)

    def _entregar(self, x):
        x = x[:, None] if self.tipo == "int16" else (x / np.float32(32768)).astype(np.float32)[:, None]
        self.ouvir(x, len(x), None, None)

    def stop(self):
        if self.ligado:
            self.ligado = False
            try:
                self.s.sendto(b"-" + self.id, self.porta)       # para de mandar: a porta vai fechar
            except OSError:
                pass

    abort = stop

    def close(self):
        self.stop()
        try:
            self.s.close()
        except OSError:
            pass


def embrulhar(sd):
    dados = os.environ.get("DESAFINA_CELULARES")
    return Som(sd, dados) if dados else sd
