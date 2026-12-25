"""O som ao vivo, num processo so dele: nada do resto do programa consegue atrasar um bloco e causar estalo.

Uso interno: python -m desafina.placa. Recebe pedidos em JSON pela entrada, responde pela saida, e divide com o programa
principal a memoria do que foi gravado (Painel e Partilha).
"""
import gc
import importlib
import json
import os
import subprocess
import sys
import threading
import time
from multiprocessing import shared_memory
from pathlib import Path

import numpy as np

from . import ESCONDIDO, PYTHON, audio, eco, microfone, som

RAIZ = Path(__file__).parents[1]
# posicoes do painel: quem escreve as seis primeiras e o programa; as outras, a placa
MIC, MUSICA, GUIA, MANDA, REAL, PAUSADO, POS, FALHAS, ATRASOS, PIOR = range(10)
CABEM = 8                                # microfones ao mesmo tempo: mais que isso, o calculo do som nao cabe no prazo
VOZ, SECOU, FILA, VOL = 16, 32, 48, 64    # um por microfone, a partir daqui
PAINEL = 80
CABECA = PAINEL * 8


def memoria(nome=None, tamanho=0):
    extra = dict(track=False) if sys.version_info >= (3, 13) else {}
    return shared_memory.SharedMemory(nome, create=nome is None, size=tamanho, **extra)


def tamanho(total, mics):
    return CABECA + 4 * total + mics * (8 * total + total // 400 + 8)


def vistas(mem, total, mics):
    """Painel, o que saiu na caixa e, de cada microfone: o som cru, a voz ja limpa e se havia voz a cada 10 ms."""
    base = CABECA + 4 * total
    cada = 8 * total + (total // 400 + 8) // 4 * 4
    return (np.ndarray(PAINEL, np.float64, mem.buf), np.ndarray(total, np.float32, mem.buf, CABECA),
            [dict(cru=np.ndarray(total, np.float32, mem.buf, base + k * cada),
                  limpa=np.ndarray(total, np.float32, mem.buf, base + k * cada + 4 * total),
                  fala=np.ndarray(total // 400 + 2, np.uint8, mem.buf, base + k * cada + 8 * total)) for k in range(mics)])


def carregar(pasta, taxa):
    """Instrumental e voz original na taxa da placa de som."""
    import soundfile as sf
    from scipy.signal import resample_poly
    saida = []
    for n in ("instrumental", "voz"):
        x, sr = sf.read(pasta / f"{n}.flac", dtype="float32", always_2d=True)
        if sr != taxa:
            g = np.gcd(sr, taxa)
            x = resample_poly(x, taxa // g, sr // g, axis=0).astype(np.float32)
        saida.append(x)
    n = min(len(x) for x in saida)
    return saida[0][:n], saida[1][:n]


def encorpar(inst, orig, taxa, alvo=-11.0, teto=0.97):
    """Sobe a musica ate o volume de uma musica pronta: tirar a voz deixa o instrumental baixo.

    Como a musica inteira ja e conhecida, os picos sao segurados antes de chegarem, sem distorcer.
    """
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    q = int(0.4 * taxa)
    p = (inst[:len(inst) // q * q] ** 2).mean(axis=1).reshape(-1, q).mean(axis=1)
    p = p[p > max(1e-7, p.mean() * 0.1)] if len(p) else p
    if not len(p):
        return inst, orig
    ganho = 10 ** (np.clip(alvo - 10 * np.log10(p.mean()), 0, 14) / 20)
    inst = inst * np.float32(ganho)
    k = np.minimum(1, teto / np.maximum(np.abs(inst).max(axis=1), 1e-6))
    n = int(0.03 * taxa)
    k = uniform_filter1d(minimum_filter1d(k, 2 * n + 1), n).astype(np.float32)
    return inst * k[:, None], orig * np.float32(ganho)


class Tocador:
    """Do lado da placa: abre o aparelho e preenche cada bloco."""

    def __init__(self, sd, pedido):
        self.pasta = Path(pedido["pasta"])
        self.volumes, self.pc = pedido["volumes"], pedido["pc"]
        self.notas, self.mics = pedido["notas"], pedido["mics"]       # mics: dict(entrada, modo, ganho, voz) de cada um
        self.taxa = self.mem = self.filtros = None
        self.streams, self.juntas, self.avisos = [], [None] * len(self.mics), []
        audio.recarregar(sd)
        ent, sai = audio.resolver(sd, self.mics[0]["entrada"], pedido["saida"])
        g = self.mics[0]["modo"]
        g = g if g and audio.mesmo_aparelho(sd, g, ent, sai) else None
        try:
            self.streams, self.modo = self.abrir(sd, ent, sai, g, pedido["folga"])
            saida = float(self.streams[-1].latency if self.juntas[0] else self.streams[0].latency[1])
            lat = float(self.streams[0].latency if self.juntas[0] else self.streams[0].latency[0])
            voltas = [self.modo["ms"] / 1000 if self.modo.get("ms") else lat + saida + 0.008]
            for k, m in enumerate(self.mics[1:], 1):
                voltas.append(self.mais_um(sd, k, m, sai, saida))
        except BaseException:
            for s in self.streams:
                s.close()
            self.streams = []
            gc.collect()
            self.soltar_memoria()
            raise
        self.resposta = dict(memoria=self.mem.name, total=self.total, n=self.n, taxa=self.taxa, modo=self.modo,
                             medido=bool(self.modo.get("ms")), voltas=voltas, saida=saida, avisos=self.avisos)

    def mais_um(self, sd, k, m, sai, latencia_saida):
        """Liga mais um microfone na mesma caixa. Devolve o delay dele, em segundos."""
        achados = [n for n in audio.aparelhos(sd)["ids_entrada"].items() if audio.nome_igual(n[0], m["entrada"])]
        if not achados or not self.juntas[0]:
            raise audio.ErroDeSom(f"Não achei o microfone {m['entrada']}. Ele está ligado?")
        ent, g = achados[0][1], m["modo"]
        g = g if g and g.get("separado") and audio.mesmo_aparelho(sd, g, ent, sai) else None
        try:
            s, junta, ritmo = audio.abrir_mic(sd, ent, ([g["ritmo"]] if g else []) + audio.ritmos_mic(sd, ent, self.taxa), self.taxa)
        except Exception as e:
            raise audio.ErroDeSom(f"Não consegui ligar o microfone {m['entrada']}. ({e})")
        self.streams.append(s)
        self.juntas[k] = junta
        ms = audio.tempo_na_folga(g, self.modo.get("folga", 1)) if g and ritmo == g["ritmo"] else None
        return ms / 1000 if ms else float(s.latency) + latencia_saida + 0.008

    def abrir(self, sd, ent, sai, guardado, folga):
        """Microfone e caixa separados; se nao der (ou for ASIO), os dois juntos."""
        def usar(junta):
            self.juntas[0] = junta
        novo = guardado if guardado and guardado.get("separado") else None
        if not guardado or guardado["modo"] != "ASIO":
            for taxa in dict.fromkeys([48000, int(sd.query_devices(sai)["default_samplerate"])]):
                base = audio.base_separada(sd, ent, sai, taxa)
                ritmos = ([novo["ritmo"]] if novo else []) + audio.ritmos_mic(sd, ent, taxa)
                for f in range(folga, len(audio.FOLGAS)):
                    try:
                        ss, modo = audio.abrir_separado(sd, base, f, ritmos, self.fabrica, usar)
                    except Exception as e:
                        self.avisos.append(f"separado {taxa} folga {f}: {e}")
                        continue
                    if novo and modo["ritmo"] == novo["ritmo"] :
                        modo["ms"] = audio.tempo_na_folga(novo, f)
                    elif guardado and not novo and guardado["modo"] == "WASAPI exclusivo" and f < 2:   # medida antiga
                        modo["ms"] = guardado["ms"] + (modo["bloco"] - guardado["bloco"]) * 1050 / taxa + 2.5
                    return ss, modo
        self.juntas[0] = None

        def fabrica(taxa, canais):
            cb, _ = self.fabrica(taxa, canais)
            return (lambda ent, saida, q, t, status: cb(saida, q, t, status, ent)), None
        s, _, modo = audio.abrir(sd, ent, sai, fabrica, guardado if guardado and not novo else None, self.avisos.append)
        return [s], modo

    def preparar(self, taxa):
        self.soltar_memoria()
        self.taxa = taxa
        self.inst, self.orig = encorpar(*carregar(self.pasta, taxa), taxa)
        self.n = len(self.inst)
        self.total = self.n + taxa
        self.mem = memoria(tamanho=tamanho(self.total, len(self.mics)))
        self.painel, self.tocou, self.sons = vistas(self.mem, self.total, len(self.mics))
        self.painel[:] = 0
        for k, m in enumerate(self.mics):       # cada microfone tem o seu volume
            self.painel[VOL + k] = m.get("vol", self.volumes["mic"])
        for i, v in ((MIC, self.volumes["mic"]), (MUSICA, self.volumes["musica"]), (GUIA, self.volumes["guia"]),
                     (MANDA, self.pc[0]), (REAL, self.pc[1])):
            self.painel[i] = v
        self.saiu = np.zeros(self.total, np.float32)
        # hora de cantar: onde ha nota, com folga antes e depois
        self.hora = np.zeros(int(self.total / taxa * 50) + 2, bool)
        for a, b in self.notas:
            self.hora[max(0, int((a - 0.4) * 50)):int((b + 0.7) * 50)] = True

    def fabrica(self, taxa, canais):
        if taxa != self.taxa:
            self.preparar(taxa)
        painel, inst, orig, tocou, sons, mics = self.painel, self.inst, self.orig, self.tocou, self.sons, self.mics
        saiu, hora, n, dez = self.saiu, self.hora, self.n, taxa // 100
        limite, limite_voz, presenca = microfone.Limitador(taxa, 0.97), microfone.Limitador(taxa, 0.85), 0.0
        ganho, manda_antes, fim_antes, sorte = 0.0, None, 0.0, np.random.default_rng(0)
        painel[POS] = painel[FALHAS] = painel[ATRASOS] = painel[PIOR] = 0
        self.filtros, vizinhos, relogio = None, microfone.Vizinhos(len(mics)), time.perf_counter
        partilha, caixa, ecos = microfone.Partilha(len(mics)), eco.Caixa(), None
        carga, conta = 0.0, 0         # quanto do prazo o bloco costuma gastar. Apertou: aprende o eco mais devagar, e o som nao falha

        def cb(sai, q, t, status, ent=None):
            nonlocal ganho, manda_antes, fim_antes, presenca, ecos, carga, conta
            inicio = relogio()
            conta += 1
            roda = min(len(mics), 4) * (1 if carga < 0.45 else 2 if carga < 0.65 else 4)
            fs = self.filtros
            if fs is None or fs[0].q != q:
                fs = []
                for k in range(len(mics)):
                    fs.append(microfone.Microfone(taxa, q, juntos=len(mics), caixa=fs[0] if fs else None, impar=bool(k % 2)))
                for f, x in zip(fs, mics):
                    f.foco.voz = x["voz"]
                self.filtros = fs
            _, v_mus, v_guia, manda, real, pausado = painel[:6].tolist()
            vols = painel[VOL:VOL + len(mics)].tolist()
            p = int(painel[POS])
            canta = bool(hora[min(int(p * 50 / taxa), len(hora) - 1)])
            crus = [audio.para_float(ent)] if ent is not None else [
                j.tirar(q) if j else np.zeros(q, np.float32) for j in self.juntas]
            if ecos is None or ecos[0].q != q:
                ecos = [eco.Eco(taxa, q) for _ in mics]
                for f, x, m in zip(fs, ecos, mics):
                    f.eco, f.eco_ganho = x, m["ganho"] ** 2
            if ent is not None:
                limpos = [ecos[0].tirar(crus[0], caixa.ler(np.arange(caixa.tocou - q, caixa.tocou) - 2.0))]
            else:
                limpos = []
                for i, (f, j, m, x) in enumerate(zip(fs, self.juntas, crus, ecos)):
                    if j is None or getattr(j, "guia", None) is None:
                        if j is not None and hasattr(j, "caixa"):
                            j.caixa = caixa
                        limpos.append(m)
                        continue
                    ap = f.apitando()
                    limpos.append(x.tirar(m, j.guia, j.inventado, ap, ap is not None and carga < 0.65 or conta % roda == i % roda))
                    if j.andou:
                        x.andar(j.andou)
            saem = [f.processar(m * x["ganho"], 4.0 * v ** 2, real, canta) for f, x, m, v in zip(fs, mics, limpos, vols)]
            y = saem[0]
            if len(fs) > 1:
                antes, agora = partilha.dividir([f.forca * f.porta ** 2 * (v > 0.02) for f, v in zip(fs, vols)], q / taxa)
                y = sum(s * np.linspace(a, b, q, dtype=np.float32) for s, a, b in zip(saem, antes, agora))
                for f, meu in zip(fs, vizinhos.ouvir([f.forca for f in fs], q / taxa)):
                    f.minha = bool(meu)
            y = limite_voz.processar(y)         # voz muito forte segura a voz, nao a musica
            alvo = 0.0 if pausado or p >= n else 1.0
            som = np.zeros((q, 2), np.float32)
            if alvo or ganho > 0:
                k = max(0, min(q, n - p))
                som[:k] = inst[p:p + k] * v_mus ** 2
                if v_guia:
                    som[:k] += orig[p:p + k] * v_guia ** 2
                if alvo != ganho:
                    som *= np.linspace(ganho, alvo, q, dtype=np.float32)[:, None]
                ganho = alvo
            # com voz, a musica abre um tiquinho de espaco (ate 2 dB), como numa mesa de som
            forca = min(1.0, float(np.sqrt((y ** 2).mean())) / 0.12)
            nova = presenca + (forca - presenca) * (1 - np.exp(-q / taxa / (0.03 if forca > presenca else 0.4)))
            som *= 1 - 0.2 * np.linspace(presenca, nova, q, dtype=np.float32)[:, None]
            presenca = nova
            musica = som.mean(axis=1)
            som += y[:, None]
            som = limite.processar(som)
            junto = som.mean(axis=1)
            so_musica = musica * limite.rampa * real
            for f in fs:
                f.tocou(junto * real, so_musica)
            caixa.guardar(junto * real, so_musica)
            if alvo:
                k = len(tocou) - p
                tocou[p:p + q] = so_musica[:k]
                for f, s, m in zip(fs, sons, crus):
                    s["cru"][p:p + q] = m[:k]
                    s["limpa"][p:p + q] = f.limpa[:k]
                    s["fala"][p // dez] |= f.fala
                saiu[p:p + q] = junto[:k]
                painel[POS] = p + q
            if manda_antes is None or manda == manda_antes:
                som *= manda
            else:
                som *= np.linspace(manda_antes, manda, q, dtype=np.float32)[:, None]
            manda_antes = manda
            if sai.shape[1] == 1:
                som = som.mean(axis=1, keepdims=True)
            if sai.dtype == np.int16:      # em 16 bits, volume baixo arredonda e chia: um ruido minimo desfaz isso
                som = np.rint(som * 32767 + sorte.random(som.shape, np.float32) - sorte.random(som.shape, np.float32))
                np.clip(som, -32767, 32767, out=som)
            else:
                np.clip(som, -0.99, 0.99, out=som)
            sai[:] = som
            for k, (f, j) in enumerate(zip(fs, self.juntas)):
                painel[VOZ + k] = f.foco.voz or 0
                painel[SECOU + k] = j.secou if j else 0
                painel[FILA + k] = (j.margem / j.taxa + max(0.0, j.excesso)) * 1000 if j else 0
            agora = relogio()
            carga += ((agora - inicio) / (q / taxa) - carga) * 0.02
            if p > taxa:
                painel[FALHAS] += bool(status)
                bloco = q / taxa
                # demorou demais, ou o Windows chamou tarde demais: a caixa ficou sem som por um instante
                if agora - inicio > bloco * 0.95 or inicio - fim_antes > bloco * 2.2:
                    painel[ATRASOS] += 1
                painel[PIOR] = max(painel[PIOR], (agora - inicio) / bloco)
            fim_antes = agora
        return cb, None

    def fechar(self, guardar):
        for f in [g for x in self.streams for g in (x.abort, x.close)]:
            try:
                f()
            except Exception:
                pass          # o aparelho pode ter sido desconectado
        if guardar:           # os ultimos 40 s, para descobrir problema de som: microfone, musica e o que saiu
            try:
                import soundfile as sf
                b = int(self.painel[POS])
                a = max(0, b - 40 * self.taxa)
                real = max(float(self.painel[REAL]), 1e-4)
                sf.write(guardar, np.stack([self.sons[0]["cru"][a:b], self.tocou[a:b] / real, self.saiu[a:b]], 1).clip(-1, 1), self.taxa, subtype="PCM_24")
            except Exception as e:
                print(f"diagnostico: {e}", file=sys.stderr)
        self.streams, self.filtros, self.saiu = [], None, None
        gc.collect()
        self.soltar_memoria()

    def soltar_memoria(self):
        self.painel = self.tocou = self.sons = None
        if self.mem:
            mem, self.mem = self.mem, None
            for f in (mem.close, mem.unlink):
                try:
                    f()
                except (BufferError, FileNotFoundError, OSError):
                    pass


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    saida, sys.stdout = sys.stdout, sys.stderr
    audio._iniciar_com()
    os.environ.setdefault("SD_ENABLE_ASIO", "1")
    sd = som.embrulhar(importlib.import_module("sounddevice"))
    importlib.import_module("scipy.signal")       # ja deixa carregado
    audio.prioridade_alta()
    gc.disable()
    tocador = None
    for ln in sys.stdin:
        d = json.loads(ln)
        r = {}
        try:
            if d["k"] == "abrir":
                if tocador:
                    tocador.fechar(None)
                    tocador = None
                tocador = Tocador(sd, d)
                r = tocador.resposta
            elif d["k"] == "fechar" and tocador:
                tocador.fechar(d.get("guardar"))
                tocador = None
                gc.collect()
        except audio.ErroDeSom as e:
            r = dict(erro=str(e))
        except Exception as e:
            r = dict(erro=f"Deu um erro no som: {e}")
        saida.write(json.dumps(r) + "\n")
        saida.flush()
    if tocador:
        tocador.fechar(None)


class Placa:
    """Do lado do programa: liga o processo do som e fala com ele."""

    def __init__(self):
        self.proc, self.trava = None, threading.Lock()

    def ligar(self):
        if self.proc is None or self.proc.poll() is not None:
            self.proc = subprocess.Popen([PYTHON, "-m", "desafina.placa"], cwd=RAIZ, creationflags=ESCONDIDO, text=True, encoding="utf-8",
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         env={**os.environ, "PYTHONIOENCODING": "utf-8", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})

    def pedir(self, **d):
        with self.trava:
            try:
                self.ligar()
                self.proc.stdin.write(json.dumps(d) + "\n")
                self.proc.stdin.flush()
                ln = self.proc.stdout.readline()
            except (OSError, ValueError):
                ln = ""
            if not ln:
                self.desligar()
                raise audio.ErroDeSom("O som parou de responder. Tente de novo.")
        r = json.loads(ln)
        if "erro" in r:
            raise audio.ErroDeSom(r["erro"])
        return r

    def desligar(self):
        p, self.proc = self.proc, None
        if p:
            try:
                p.stdin.close()
                p.wait(3)
            except Exception:
                p.kill()


PLACA = Placa()

if __name__ == "__main__":
    main()
