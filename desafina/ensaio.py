"""O teste rapido antes da musica: toca um trecho com os microfones ligados, mas sem a voz sair na caixa.

Diz se o computador da conta de tudo ao mesmo tempo e, de cada microfone, ate que volume da para ir sem microfonia.
"""
import json
import math
import time

import numpy as np

from .placa import ATRASOS, FALHAS, PIOR, PLACA, POS, VOL, memoria, vistas

SEGURA = 6.0            # dB: quanto o cancelador de eco aguenta alem do ponto em que o microfone comecaria a apitar
SEGURA_CELULAR = 4.0


def volta_do_som(tocou, cru, taxa):
    """Quanto da caixa volta para o microfone na frequencia em que volta mais forte (dB). None se quase nada volta."""
    n = 1 << int(math.log2(len(tocou) * 2 - 1))
    X, Y = np.fft.rfft(tocou, 2 * n), np.fft.rfft(cru, 2 * n)
    c = np.fft.irfft(Y * np.conj(X) / (np.abs(X * Y) + 1e-9))[:int(0.4 * taxa)]
    atraso = max(0, int(np.abs(c).argmax()) - int(0.004 * taxa))
    x, y, q = tocou[:len(tocou) - atraso], cru[atraso:], 8192
    if len(x) < 6 * q:
        return None
    j = np.hanning(q)
    a, b = (np.stack([np.fft.rfft(v[i:i + q] * j) for i in range(0, len(x) - q, q // 2)]) for v in (x, y))
    xx, yy, xy = (np.abs(a) ** 2).mean(0) + 1e-12, (np.abs(b) ** 2).mean(0) + 1e-12, (b * np.conj(a)).mean(0)
    certeza = np.abs(xy) ** 2 / (xx * yy)
    h2 = np.abs(xy / xx) ** 2
    f = np.fft.rfftfreq(q, 1 / taxa)
    vale = (f > 150) & (f < 9000) & (certeza > 0.5) & (xx > xx.max() * 1e-6)
    if vale.sum() < 12:
        return None
    # media de uns vizinhos: um ponto solto e acaso, nao e a sala
    k = np.ones(5)
    m = np.convolve(h2 * vale, k, "same") / np.maximum(1, np.convolve(vale, k, "same"))
    return float(10 * np.log10(m[vale].max() + 1e-12))


def teto(volta, ganho, real, celular=False):
    """O maior volume (0 a 1) deste microfone sem apitar."""
    if volta is None:
        return 1.0
    cheio = volta + 20 * math.log10(max(1e-3, 4 * ganho * real))         # com o volume no maximo
    return round(float(np.clip(10 ** (((SEGURA_CELULAR if celular else SEGURA) - cheio) / 40), 0.25, 1)), 2)


def testar(pasta, mics, saida, volumes, pc, folga, mostrar=lambda p: None, segundos=4.0, placa=PLACA):
    """Um trecho do meio da musica. Devolve dict(falhas, pior, voltas do som em dB, folga e avisos)."""
    notas = json.loads((pasta / "melodia.json").read_text(encoding="utf-8"))["notas"]
    modo = mics[0]["modo"]
    real = lambda m: (pc.fator(m), pc.ganho) if pc else (1.0, 1.0)
    r = placa.pedir(k="abrir", pasta=str(pasta), saida=saida, volumes=dict(volumes, mic=0.0, guia=0.0), folga=folga,
                    pc=real(modo["modo"] if modo else ""), notas=[n[:2] for n in notas], mics=[dict(m, vol=0.0, voz=None) for m in mics])
    mem = memoria(r["memoria"])
    painel, tocou, sons = vistas(mem, r["total"], len(mics))
    try:
        taxa, total = r["taxa"], segundos + 1.6
        painel[VOL:VOL + len(mics)] = 0.0
        painel[:6] = (0.0, volumes["musica"], 0.0, *real(r["modo"]["modo"]), 0.0)
        comeco = notas[len(notas) // 3][0] if notas else 0
        comeco = int(max(0, min(comeco, r["n"] / taxa - total - 1)) * taxa)
        for _ in range(40):             # a placa tambem escreve aqui: repete ate pegar
            time.sleep(0.02)
            if painel[POS] >= comeco:
                break
            painel[POS] = comeco
        antes, a = None, 0
        t0 = time.monotonic()
        while (t := time.monotonic() - t0) < total:
            time.sleep(0.05)
            mostrar(min(1.0, t / total))
            if antes is None and t > 1.4:       # o comeco sempre tropeca, enquanto tudo liga
                antes, a, painel[PIOR] = painel[FALHAS] + painel[ATRASOS], int(painel[POS]), 0.0
        b = int(painel[POS]) - 512
        falhas, pior = int(painel[FALHAS] + painel[ATRASOS] - (antes or 0)), float(painel[PIOR])
        voltas = [volta_do_som(np.array(tocou[a:b]), np.array(s["cru"][a:b]), taxa) if b - a > taxa else None for s in sons]
        return dict(falhas=falhas, pior=round(pior, 2), voltas=voltas, real=real(r["modo"]["modo"])[1], andou=b > a,
                    folga=r["modo"].get("folga", folga), avisos=r["avisos"])
    finally:
        painel = tocou = sons = None
        try:
            mem.close()
        except BufferError:
            pass
        placa.pedir(k="fechar", guardar=None)
