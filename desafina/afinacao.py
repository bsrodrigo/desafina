"""Afinacao: descobre a nota cantada, monta a melodia da musica e da a pontuacao."""
import collections

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import resample_poly

TAXA = 16000          # taxa usada para medir a nota
PASSO = 0.02          # uma medida a cada 20 ms
JANELA = 640          # 40 ms
ATRASO_MAX = 228      # 70 Hz
QUADRO = JANELA + ATRASO_MAX


def yin(quadros, limiar=0.15):
    """Nota (MIDI) e clareza (0 a 1) de cada quadro, pelo metodo YIN."""
    x = np.asarray(quadros, np.float64)
    x = x - x.mean(axis=1, keepdims=True)
    n = 2048
    r = np.fft.irfft(np.conj(np.fft.rfft(x[:, :JANELA], n)) * np.fft.rfft(x, n), n)[:, :ATRASO_MAX + 1]
    ac = np.concatenate([np.zeros((len(x), 1)), np.cumsum(x ** 2, axis=1)], axis=1)
    lag = np.arange(ATRASO_MAX + 1)
    energia = ac[:, lag + JANELA] - ac[:, lag] if QUADRO >= JANELA + ATRASO_MAX else None
    d = np.maximum(energia[:, :1] + energia - 2 * r, 0)
    c = np.ones_like(d)
    c[:, 1:] = d[:, 1:] * lag[1:] / (np.cumsum(d[:, 1:], axis=1) + 1e-12)
    ini = TAXA // 1100
    faixa = c[:, ini:]
    tem = (faixa < limiar).any(axis=1)
    k = np.where(tem, (faixa < limiar).argmax(axis=1), faixa.argmin(axis=1)) + ini
    linhas = np.arange(len(x))
    for _ in range(ATRASO_MAX):  # desce ate o fundo do vale
        prox = np.minimum(k + 1, ATRASO_MAX)
        desce = c[linhas, prox] < c[linhas, k]
        if not desce.any():
            break
        k = np.where(desce, prox, k)
    a, b, e = c[linhas, k - 1], c[linhas, k], c[linhas, np.minimum(k + 1, ATRASO_MAX)]
    den = a - 2 * b + e
    ajuste = np.where(np.abs(den) > 1e-9, 0.5 * (a - e) / np.where(np.abs(den) > 1e-9, den, 1), 0)
    f = TAXA / (k + np.clip(ajuste, -0.5, 0.5))
    return 69 + 12 * np.log2(f / 440), np.clip(1 - b, 0, 1)


def _reamostrar(x, taxa):
    g = np.gcd(TAXA, int(taxa))
    return resample_poly(x, TAXA // g, int(taxa) // g).astype(np.float32)


def _detectar(x):
    """Nota e certeza a cada 20 ms com o SwiftF0, uma rede pequena treinada para voz com ruido."""
    from swift_f0 import SwiftF0
    r = SwiftF0(spin=False).detect(x, TAXA, fmin=65, fmax=1050)
    t = np.arange(int(len(x) / TAXA / PASSO)) * PASSO
    j = np.clip(np.searchsorted(r.timestamps, t), 1, len(r.timestamps) - 1)
    j -= (t - r.timestamps[j - 1]) < (r.timestamps[j] - t)   # o quadro mais perto
    return 69 + 12 * np.log2(np.maximum(r.pitch_hz[j], 1) / 440), r.confidence[j]


def curva_principal(voz, taxa, palavras=()):
    """Melodia da voz principal a cada 20 ms (NaN quando ela nao canta)."""
    x = _reamostrar(voz, taxa)
    midi, certeza = _detectar(x / (np.abs(x).max() + 1e-9) * 0.9)
    n, q = len(midi), int(PASSO * TAXA)
    forca = np.sqrt((x[:n * q].reshape(n, q) ** 2).mean(axis=1))
    alto = np.percentile(forca, 95) + 1e-9
    voz_ali = (certeza > 0.5) & (forca > alto * 0.03)
    for a, b in trechos(~voz_ali):     # emenda buraquinhos de consoante dentro da mesma nota
        if 0 < a and b < n and b - a <= 4 and abs(midi[a - 1] - midi[b]) < 1.2:
            midi[a:b] = np.linspace(midi[a - 1], midi[b], b - a)
            voz_ali[a:b] = True
    c = np.where(voz_ali, midi, np.nan)
    if len(palavras):
        tp = np.array([t for _, t in palavras])
        for a, b in trechos(voz_ali):  # som fraco longe de qualquer palavra e sobra de instrumento
            longe = np.abs(tp - (a + b) / 2 * PASSO).min() > 2.5 + (b - a) * PASSO / 2
            if longe and np.sqrt((forca[a:b] ** 2).mean()) < alto * 0.35:
                c[a:b] = np.nan
    segs = [(a, b) for a, b in trechos(~np.isnan(c))]
    for a, b in segs:
        if b - a < 5:
            c[a:b] = np.nan
            continue
        base = median_filter(c[a:b], size=min(25, b - a), mode="nearest")
        t = c[a:b] - 12 * np.round((c[a:b] - base) / 12)
        c[a:b] = median_filter(t, size=3, mode="nearest")
    segs = [(a, b, np.median(c[a:b])) for a, b in trechos(~np.isnan(c))]
    for k in range(1, len(segs) - 1):  # trecho curto uma oitava fora dos dois vizinhos
        (a, b, m), antes, depois = segs[k], segs[k - 1][2], segs[k + 1][2]
        d = round((m - (antes + depois) / 2) / 12)
        if d and (b - a) * PASSO < 0.6 and abs(antes - depois) < 7 and abs(m - 12 * d - (antes + depois) / 2) < 5:
            c[a:b] -= 12 * d
    return c


def curva(voz, taxa):
    """Nota da voz a cada 20 ms (NaN quando ninguem canta)."""
    x = _reamostrar(voz, taxa)
    passo = int(PASSO * TAXA)
    x = np.pad(x, (QUADRO // 2, QUADRO))
    n = (len(x) - QUADRO) // passo
    midi, clareza, forca = np.empty(n), np.empty(n), np.empty(n)
    quadros = np.lib.stride_tricks.sliding_window_view(x, QUADRO)[::passo][:n]
    for i in range(0, n, 2000):
        midi[i:i + 2000], clareza[i:i + 2000] = yin(quadros[i:i + 2000])
        forca[i:i + 2000] = np.sqrt((quadros[i:i + 2000].astype(np.float64) ** 2).mean(axis=1))
    alto = np.percentile(forca, 97) + 1e-9
    vozeado = (clareza > 0.72) & (forca > alto * 0.045) & (midi > 33) & (midi < 90)
    limpo = np.where(vozeado, midi, np.nan)
    # tira pulos de oitava e tremidas soltas, trecho por trecho
    for a, b in trechos(vozeado):
        if (b - a) * PASSO < 0.08:
            limpo[a:b] = np.nan
            continue
        t = limpo[a:b]
        base = median_filter(t, size=min(25, b - a), mode="nearest")
        t = t - 12 * np.round((t - base) / 12)
        limpo[a:b] = median_filter(t, size=min(5, b - a), mode="nearest")
    return limpo


def trechos(mascara):
    """Pares (inicio, fim) dos trechos verdadeiros."""
    m = np.concatenate([[0], np.asarray(mascara, np.int8), [0]])
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def notas(c, inicios=()):
    """Agrupa a curva em notas: lista de [inicio s, fim s, midi]. Palavra nova comeca nota nova."""
    saida, pedacos = [], []
    for a, b in trechos(~np.isnan(c)):
        cortes = [k for k in (int(t / PASSO) for t in inicios) if a + 5 < k < b - 5]
        pontas = [a, *cortes, b]
        pedacos += list(zip(pontas, pontas[1:]))
    for a, b in pedacos:
        i = a
        while i < b:
            j, soma = i + 1, c[i]
            centro = c[i]
            fora = 0
            while j < b:
                if abs(c[j] - centro) > 0.8:
                    fora += 1
                    if fora >= 4:
                        j -= 3
                        break
                else:
                    fora = 0
                    soma += c[j]
                    centro = np.median(c[max(i, j - 15):j + 1])
                j += 1
            j = max(j, i + 1)
            if (j - i) * PASSO >= 0.1:
                saida.append([round(float(i * PASSO), 3), round(float(j * PASSO), 3), round(float(np.median(c[i:j])), 2)])
            i = j
    return saida


def _patamares(p, minimo=10, custo=14.0):
    """Divide a curva de uma silaba nas notas que ela tem. Vibrato e escorregao nao viram nota."""
    n = len(p)
    if n < 2 * minimo:
        return [(0, n)]
    s1, s2 = np.concatenate([[0], np.cumsum(p)]), np.concatenate([[0], np.cumsum(p ** 2)])
    melhor, de = np.full(n + 1, 1e18), np.zeros(n + 1, int)
    melhor[0] = -custo
    for j in range(minimo, n + 1):
        i = np.arange(0, j - minimo + 1)
        m = j - i
        c = melhor[i] + custo + (s2[j] - s2[i]) - (s1[j] - s1[i]) ** 2 / m
        k = int(c.argmin())
        melhor[j], de[j] = c[k], k
    cortes, j = [n], n
    while j > 0:
        j = de[j]
        cortes.append(j)
    cortes = cortes[::-1]
    segs = [[a, b] for a, b in zip(cortes, cortes[1:])]
    while len(segs) > 1:     # vizinhas a menos de 0,8 semitom sao a mesma nota
        ms = [np.median(p[a:b]) for a, b in segs]
        d = np.abs(np.diff(ms))
        k = int(d.argmin())
        if d[k] >= 0.8:
            break
        segs[k:k + 2] = [[segs[k][0], segs[k + 1][1]]]
    return [tuple(x) for x in segs]


def notas_da_letra(c, inicios, fins):
    """Uma nota por silaba (mais, se a silaba passeia por notas diferentes). inicios/fins: segundos de cada silaba."""
    saida = []
    for a, b in zip(inicios, fins):
        i, j = max(0, int(round(a / PASSO)) - 2), min(len(c), int(round(b / PASSO)))
        canta = np.where(~np.isnan(c[i:j]))[0]
        if not len(canta):
            continue
        pausa = np.where(np.diff(canta) > 12)[0]      # mais de 0,25 s parado: a silaba acabou
        if len(pausa) and pausa[0] < 4:               # so um resto antes da silaba de verdade
            canta = canta[pausa[0] + 1:]
            pausa = np.where(np.diff(canta) > 12)[0]
        if len(pausa):
            canta = canta[:pausa[0] + 1]
        i, j = i + canta[0], i + canta[-1] + 1
        p = c[i:j].copy()
        buraco = np.isnan(p)
        p[buraco] = np.interp(np.where(buraco)[0], np.where(~buraco)[0], p[~buraco])
        if len(p) < 3:
            continue
        for x, y in _patamares(p):
            corpo = p[x:y] if y - x < 8 else p[x + 2:y - 1]   # sem o ataque e a soltura
            saida.append([i + x, i + y, float(np.median(corpo))])
    # nao deixa uma nota invadir a proxima nem nota-relampago sobrar
    saida.sort()
    limpas = []
    for n in saida:
        if limpas and n[0] < limpas[-1][1]:
            limpas[-1][1] = n[0]
            if limpas[-1][1] - limpas[-1][0] < 3:
                limpas.pop()
        limpas.append(list(n))
    # silaba relampago (menos de 0,1 s) entra na nota encostada nela: ninguem consegue ler nem acertar uma barra dessas
    k = 0
    while k < len(limpas):
        n = limpas[k]
        if n[1] - n[0] < 5:
            if k + 1 < len(limpas) and limpas[k + 1][0] - n[1] <= 3:
                limpas[k + 1][0] = n[0]
            elif k and n[0] - limpas[k - 1][1] <= 3:
                limpas[k - 1][1] = n[1]
            limpas.pop(k)
        else:
            k += 1
    if not limpas:
        return []
    # afinacao geral da gravacao (nem toda musica esta em 440 Hz) e arredonda para o semitom
    peso = np.array([n[1] - n[0] for n in limpas], float)
    alt = np.array([n[2] for n in limpas])
    giro = np.angle((peso * np.exp(2j * np.pi * alt)).sum()) / (2 * np.pi)
    return [[round(a * PASSO, 3), round(b * PASSO, 3), round(float(np.round(m - giro) + giro), 2)] for a, b, m in limpas]


def juntar_curvas(principal, todos):
    """A voz principal; onde ela some por mais de 0,8 s e o coral segue cantando, a melodia e a do coral."""
    c = principal.copy()
    n = min(len(c), len(todos))
    for a, b in trechos(np.isnan(principal[:n])):
        if b - a > 40:
            c[a + 5:b - 5] = todos[a + 5:b - 5]
    return c


def completar(c, ns):
    """Junta as notas da voz que ficou fora da letra, para nenhum trecho cantado passar sem barra."""
    fora = c.copy()
    for a, b, _ in ns:
        fora[max(0, int(a / PASSO) - 6):int(b / PASSO) + 6] = np.nan
    for a, b in trechos(~np.isnan(fora)):
        if b - a < 15:       # menos de 0,3 s e respiro ou sobra de outra nota
            fora[a:b] = np.nan
    extras = notas_soltas(fora)
    if not extras or not ns:
        return ns or extras
    giro = ns[0][2] - round(ns[0][2])      # na mesma afinacao das outras
    return sorted(ns + [[a, b, round(round(m - giro) + giro, 2)] for a, b, m in extras])


def notas_soltas(c):
    """Sem letra: cada trecho cantado sem pausa vira as notas que tiver."""
    grupos = []
    for a, b in trechos(~np.isnan(c)):
        if grupos and a - grupos[-1][1] <= 3:
            grupos[-1][1] = b
        else:
            grupos.append([a, b])
    grupos = [g for g in grupos if g[1] - g[0] >= 5]
    return notas_da_letra(c, [a * PASSO + 0.04 for a, _ in grupos], [b * PASSO for _, b in grupos])


def curva_das_notas(ns, n):
    """A referencia da pontuacao e a propria nota desenhada na tela."""
    c = np.full(n, np.nan)
    for a, b, m in ns:
        c[int(round(a / PASSO)):int(round(b / PASSO))] = m
    return c


def dobrar(dif):
    """Diferenca em semitons ignorando a oitava (-6 a 6)."""
    return (dif + 6) % 12 - 6


class Pontuador:
    """Compara a voz ao vivo com a melodia. Cada 20 ms de melodia vale de 0 a 1."""
    FOLGA = 6         # aceita ate 120 ms adiantado ou atrasado
    CHUTE = 0.22      # quanto se acerta cantando qualquer coisa
    DE_QUANTAS, MAIS = 10, 6      # combo: a cada 10 notas certas seguidas, 1 ponto a mais, ate 6 na musica
    CHEIO = 0.88      # acerto que ja vale 100 (consoantes e respiros nao contam)

    def __init__(self, ref, lista_notas, linhas=()):
        """ref: a curva do cantor, so onde ha nota. Vale acertar a nota desenhada ou o que ele cantou de fato."""
        self.canto = np.asarray(ref, float)
        self.ref = curva_das_notas(lista_notas, len(self.canto))
        self.tem = ~np.isnan(self.ref)
        self.total = max(1, int(self.tem.sum()))
        self.cred = np.zeros(len(self.ref))
        self.cantou = np.zeros(len(self.ref), bool)
        self.melodia = np.zeros(len(self.ref), bool)    # cantou perto da melodia: conversa fica de fora
        self.notas = lista_notas
        self.linhas = list(linhas)
        self.prox = 0
        self.combo, self.maior, self.bonus, self.calada = 0, 0, 0, 0
        self.vezes = None           # batalha: so as notas da propria vez contam para o combo
        self.oitava, self.firme = 0.0, False
        self.saltos = collections.deque(maxlen=100)     # 2 s de voz

    def ouvir(self, t, midi):
        """Recebe uma medida (NaN = silencio). Devolve (altura para desenhar, acertou), ou (None, False) sem voz.

        A oitava nao conta para os pontos: quem canta uma oitava abaixo ou acima acerta igual. No desenho, a voz fica
        numa oitava fixa (a que a pessoa esta usando), para subir e descer de verdade quando ela sobe e desce.
        """
        i = int(round(t / PASSO))
        if not 0 <= i < len(self.ref) or np.isnan(midi):
            return None, False
        a, b = max(0, i - self.FOLGA), min(len(self.ref), i + self.FOLGA + 1)
        perto = self.ref[a:b]
        ok = ~np.isnan(perto)
        if not ok.any():
            return float(midi + self.oitava), False
        dif = dobrar(midi - perto[ok])
        k = int(np.abs(dif).argmin())
        melhor, alvo = float(dif[k]), float(perto[ok][k])
        canto = dobrar(midi - self.canto[a:b])
        if not np.isnan(canto).all():
            melhor = min(melhor, float(np.nanmin(np.abs(canto))), key=abs)
        q = float(np.clip(1.5 - abs(melhor), 0, 1))
        if self.tem[i]:
            self.cred[i] = max(self.cred[i], q)
            self.cantou[i] = True
            self.melodia[i] = abs(melhor) < 2.5
            alvo = float(self.ref[i])
        # oitava do desenho: a que deixou a voz mais perto da melodia nos ultimos segundos
        self.saltos.append(midi - alvo)
        if len(self.saltos) >= 15:
            meio = float(np.median(self.saltos))
            if abs(meio + self.oitava) > 7.5 or not self.firme:
                self.oitava, self.firme = -12.0 * round(meio / 12), True
        elif not self.firme:
            self.oitava = -12.0 * round((midi - alvo) / 12)
        if q > 0.5:                  # acertou: desenha em cima da nota, seja qual for a oitava
            return float(alvo + dobrar(midi - alvo)), True
        return float(midi + self.oitava), False

    def esquecer(self, instantes):
        """Estes instantes nao eram a voz desta pessoa: e como se ela tivesse ficado calada."""
        for t in instantes:
            i = int(round(t / PASSO))
            if 0 <= i < len(self.ref):
                self.cred[i], self.cantou[i], self.melodia[i] = 0.0, False, False

    def fechar_notas(self, t):
        """Notas que terminaram ate t: lista de [indice, 1 acertou, 0 errou, -1 nao cantou]."""
        saida = []
        while self.prox < len(self.notas) and self.notas[self.prox][1] + 0.05 < t:
            a, b, _ = self.notas[self.prox]
            q = slice(int(a / PASSO), max(int(a / PASSO) + 1, int(b / PASSO)))
            bom = bool(self.cred[q].mean() > 0.5)
            saida.append([self.prox, 1 if bom else 0 if self.cantou[q].mean() > 0.2 else -1])
            if self.vezes is None or any(x <= q.start < y for x, y in self.vezes):
                self._combo(saida[-1][1])
            self.prox += 1
        return saida

    def _combo(self, como):
        """Errar quebra. Pular uma nota so (um respiro) nao soma nem quebra; pular duas seguidas quebra."""
        self.calada = self.calada + 1 if como < 0 else 0
        if como > 0:
            self.combo += 1
            self.maior = max(self.maior, self.combo)
            if self.combo % self.DE_QUANTAS == 0:
                self.bonus = min(self.MAIS, self.bonus + 1)
        elif como == 0 or self.calada > 1:
            self.combo = 0

    def _com_bonus(self, pts):
        return min(100, pts + self.bonus) if pts > 0 else pts

    def _nota(self, cred, cantou, total):
        return float(np.clip((cred.sum() - self.CHUTE * cantou.sum()) / ((self.CHEIO - self.CHUTE) * total), 0, 1) * 100)

    def pontos(self, t=None):
        n = len(self.ref) if t is None else min(len(self.ref), max(0, int(t / PASSO)))
        return self._com_bonus(round(self._nota(self.cred[:n], self.cantou[:n], self.total)))

    def parcial(self, t):
        """Parou no meio: nota so do que ja passou, e quanto da melodia foi cantado (0 a 1)."""
        n = min(len(self.ref), max(0, int(t / PASSO)))
        passou = int(self.tem[:n].sum())
        return self._com_bonus(round(self._nota(self.cred[:n], self.cantou[:n], max(1, passou)))), passou / self.total

    def frases(self):
        """Trechos (em passos) que contam como uma vez de cantar: os versos; sem letra, as pausas da melodia."""
        if self.linhas:
            cortes = [int(max(0, ln["a"] - 0.15) / PASSO) for ln in self.linhas]
        else:
            cortes = [int(b[0] / PASSO) for a, b in zip(self.notas, self.notas[1:]) if b[0] - a[1] > 0.8]
        cortes = sorted({0, *cortes, len(self.ref)})
        return list(zip(cortes, cortes[1:]))

    def individual(self, t=None):
        """Para quem divide a musica: (nota so do que a pessoa cantou, parte da melodia que ela cantou, 0 a 1).

        Em cada frase conta do comeco ao fim do que ela cantou: errar ou pular nota no meio pesa, a vez do outro nao.
        Quem canta menos de 15% da musica nao chega a nota cheia, para um pedacinho facil nao ganhar de todo mundo.
        """
        n = len(self.ref) if t is None else min(len(self.ref), max(0, int(t / PASSO)))
        vale = np.zeros(len(self.ref), bool)
        for a, b in self.frases():
            k = a + np.where(self.cantou[a:min(b, n)])[0]
            if len(k) >= max(20, 0.2 * self.tem[a:min(b, n)].sum()):       # menos que isso e barulho ou a voz do outro
                vale[k[0]:k[-1] + 1] = True
        vale &= self.tem
        soma, passou = int(vale.sum()), max(1, int(self.tem[:n].sum()))
        if not soma:
            return 0, 0.0
        parte = soma / passou
        return self._com_bonus(round(self._nota(self.cred[vale], self.cantou[vale], soma) * min(1.0, parte / 0.15))), parte

    VEZ = 250         # 5 s de melodia: menos que isso troca rapido demais para acompanhar

    def repartir(self, n):
        """Batalha: divide a musica entre n pessoas, verso a verso. Lista de (inicio, fim, quem canta), em passos.

        Cada um canta sozinho uma vez e depois todos juntos, ate o fim, que e sempre junto. A vez vai para quem ainda
        cantou menos, para ninguem ficar com a musica toda.
        """
        vezes, a = [], 0
        for _, b in self.frases():
            if self.tem[a:b].sum() >= self.VEZ:
                vezes.append([a, b])
                a = b
        if a < len(self.ref):
            if vezes and self.tem[a:].sum() < self.VEZ / 2:
                vezes[-1][1] = len(self.ref)
            else:
                vezes.append([a, len(self.ref)])
        todos, feito, saida = list(range(n)), [0] * n, []
        for k, (a, b) in enumerate(vezes):
            quem = todos
            if k % (n + 1) < n and (k < len(vezes) - 1 or not k):
                antes = saida[-1][2] if saida else []
                quem = [min(todos, key=lambda i: (feito[i], [i] == antes, i))]
                feito[quem[0]] += int(self.tem[a:b].sum())
            saida.append((a, b, quem))
        return saida

    def batalha(self, minhas, alheias, t=None):
        """Nota (com decimais) so das vezes da pessoa, e quantos pontos perdeu cantando na vez dos outros.

        Ficar calado na propria vez ja conta zero ali. A vez alheia so conta como invadida se a pessoa cantou uma boa
        parte dela: entrar um pouco antes ou sair um pouco depois nao custa nada.
        """
        n = len(self.ref) if t is None else min(len(self.ref), max(0, int(t / PASSO)))
        meu = np.zeros(len(self.ref), bool)
        for a, b in minhas:
            meu[a:b] = True
        meu &= self.tem
        total = max(1, int(meu.sum()))
        meu[n:] = False
        invadiu = 0
        for a, b in alheias:
            tem = self.tem[a:min(b, n)]
            if tem.sum() >= 50 and (self.melodia[a:min(b, n)] & tem).sum() > 0.4 * tem.sum():
                invadiu += int((self.melodia[a:min(b, n)] & tem).sum())
        return self._com_bonus(self._nota(self.cred[meu], self.cantou[meu], total)), min(50.0, 60.0 * invadiu / total)

    def por_linha(self, ate=1e9):
        """Nota de cada verso com melodia suficiente: lista de [texto, nota]."""
        saida = []
        for ln in self.linhas:
            if ln["b"] > ate:
                continue
            a, b = int(max(0, ln["a"]) / PASSO), int(max(0, ln["b"]) / PASSO)
            n = int(self.tem[a:b].sum())
            if n >= 25 and ln["texto"] and ln["texto"] != "♪":
                saida.append([ln["texto"], round(self._nota(self.cred[a:b], self.cantou[a:b], n))])
        return saida


def medir_ao_vivo(mic, taxa, centros):
    """Nota e clareza em instantes (em amostras) de um trecho gravado."""
    meia = int(QUADRO / TAXA * taxa / 2) + 8
    a, b = centros[0] - meia, centros[-1] + meia
    if a < 0:
        trecho = np.concatenate([np.zeros(-a, np.float32), mic[:b]])
    else:
        trecho = mic[a:b]
    x = _reamostrar(trecho, taxa)
    quadros, forca = [], []
    for c in centros:
        i = max(0, int((c - a) * TAXA / taxa) - QUADRO // 2)
        q = x[i:i + QUADRO]
        quadros.append(np.pad(q, (0, QUADRO - len(q))))
        forca.append(float(np.sqrt((quadros[-1] ** 2).mean())))
    midi, clareza = yin(np.array(quadros), 0.2)
    return midi, clareza, forca
