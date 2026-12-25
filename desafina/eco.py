"""Tira do microfone o som da caixa: o programa sabe o que mandou tocar, aprende como a sala devolve isso e subtrai.

Quem ensina e so a musica, que nao tem nada a ver com a voz de quem canta. Se a propria voz saindo da caixa tambem ensinasse,
o filtro aprenderia a apagar a pessoa. Mas o que ele subtrai e tudo o que a caixa tocou, voz e musica.
"""
import math

import numpy as np

ALCANCE = 0.24          # atraso maximo entre sair da caixa e chegar aqui, com o eco da sala
MEMORIA = 0.999         # a mao balanca o tempo todo: esquece um pouco a cada bloco

CUIDADO, COMECO = 2.5, 0.005


class Caixa:
    """O que a caixa tocou nos ultimos segundos: tudo, e so a musica. Um para todos os microfones."""
    TAM = 1 << 16

    def __init__(self):
        self.sons, self.tocou = np.zeros((2, self.TAM), np.float32), 0

    def guardar(self, tudo, musica):
        i = np.arange(self.tocou, self.tocou + len(tudo)) % self.TAM
        self.sons[0, i], self.sons[1, i] = tudo, musica
        self.tocou += len(tudo)

    def ler(self, pos):
        """Entre as amostras, com a mesma curva que a fila do microfone usa."""
        i = np.floor(pos).astype(np.int64)
        f = (pos - i).astype(np.float32)
        a, b, c, d = (self.sons[:, (i + k) % self.TAM] for k in (-1, 0, 1, 2))
        return b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))


class Eco:
    """Filtro de Kalman por frequencia, em pedacos do tamanho do bloco: nao acrescenta atraso nenhum."""

    def __init__(self, taxa, q):
        self.q, self.n = q, math.ceil(ALCANCE * taxa / q)
        f, n = q + 1, self.n
        # caixa inteira e so a musica, guardadas em dobro: assim os ultimos n pedacos estao sempre seguidos, sem copiar
        self.t, self.m = (np.zeros((2 * n, f), np.complex64) for _ in range(2))
        self.w = np.zeros((n, f), np.complex64)             # o que aprendeu
        self.forca, self.velha = np.zeros(f, np.float32), 0
        self.c = np.full((n, f), COMECO, np.float32)          # quanto ainda desconfia de cada pedaco
        self.s = np.full(f, 1e-3, np.float32)               # voz e ruido: o que nao da para prever
        self.x = np.zeros((2, 2 * q), np.float32)
        self.vez, self.i, self.entra, self.sobra, self.a2 = 0, 0, 1e-9, 1e-9, MEMORIA ** (2 * q / 480)
        self.faltou = 0
        self.ap, self.sabe, self.dt = 0.2 * q / 480, 0.0, q / taxa      # sabe: segundos de musica ja ouvidos

    def andar(self, blocos):
        """A referencia mudou de lugar em um bloco inteiro: o que ja foi aprendido anda junto."""
        for v in (self.w, self.c):
            v[:] = np.roll(v, blocos, 0)
        self.w[0 if blocos > 0 else -1] = 0

    def quanto(self):
        """Quanto da caixa chega aqui em cada frequencia, em potencia, pelo que ja aprendeu."""
        self.velha -= 1
        if self.velha < 0:
            self.forca, self.velha = (self.w.real ** 2 + self.w.imag ** 2).sum(0), 3
        return self.forca

    def tirar(self, y, caixa, inventado=False, apito=None, aprende=True):
        """y: o microfone; caixa: (tudo, musica) no mesmo ritmo dele. inventado: o Wi-Fi falhou e este som foi repetido.
        apito: as frequencias que estao apitando. Ali quem ensina e o proprio apito, que e forte e certo: ele mesmo mostra o caminho.
        aprende: tirar e barato, aprender e caro. Com varios microfones, um aprende por vez."""
        q, n = self.q, self.n
        self.x[:, :q] = self.x[:, q:]
        self.x[:, q:] = caixa
        self.i = i = (self.i - 1) % n                       # o pedaco mais novo; os outros vem em volta
        self.t[i], self.m[i] = self.t[i + n], self.m[i + n] = np.fft.rfft(self.x)
        if inventado:
            return y
        t, m = self.t[i:i + n], self.m[i:i + n]
        e = y - np.fft.irfft(np.einsum('ij,ij->j', t, self.w))[q:].astype(np.float32)
        E = np.fft.rfft(np.concatenate([np.zeros(q, np.float32), e])).astype(np.complex64)
        e2 = np.abs(E) ** 2
        self.s += self.ap * (e2 - self.s)
        voz = np.maximum(self.s, e2) * CUIDADO         # a voz que entra de repente nao pode ensinar nada
        if apito is not None:
            voz = np.where(apito, voz * 0.2, voz)
        self.faltou += 1
        if aprende:
            self._aprender(t, m, E, voz, apito)
        if float((caixa[1] ** 2).mean()) > 1e-6:
            self.sabe += self.dt
        # nunca pode piorar: se o que sobrou e mais forte do que o que entrou, aprendeu errado
        k = 1 - math.exp(-q / 480 / 8)
        self.entra += k * (float((y ** 2).mean()) - self.entra)
        self.sobra += k * (float((e ** 2).mean()) - self.sobra)
        if self.sobra > 1.3 * self.entra + 1e-9:
            self.w *= 0.6
            self.c = np.maximum(self.c, 0.005)
            return y
        return e

    def _aprender(self, t, m, E, voz, apito):
        q, n = self.q, self.n
        a2, self.faltou = self.a2 ** min(self.faltou, 8), 0         # os blocos pulados tambem envelhecem o que se sabe
        if apito is not None:
            m = np.where(apito, t, m)
        m2 = m.real ** 2 + m.imag ** 2
        passo = self.c / ((m2 * self.c).sum(0) * 0.5 + voz + 1e-5)
        self.w += passo * m.conj() * E
        for _ in range(4):                                  # cada pedaco so pode valer por um bloco: confere alguns por vez
            v = self.vez = (self.vez + 1) % n
            h = np.fft.irfft(self.w[v])
            h[q:] = 0
            self.w[v] = np.fft.rfft(h)
        self.c = a2 * (1 - 0.5 * passo * m2) * self.c + (1 - a2) * (self.w.real ** 2 + self.w.imag ** 2) + 1e-9
