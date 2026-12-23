"""Limpeza do microfone ao vivo, sem somar delay: tira a propria caixa de som, o chiado e a microfonia."""
import collections

import numpy as np
from scipy.signal import butter, sosfilt

try:        # a mesma conta do sosfilt, sem as conferencias dele, que demoram mais do que a conta
    from scipy.signal._sosfilt import _sosfilt
    _sosfilt(np.array([[1., 0, 0, 1, 0, 0]]), np.zeros((1, 8)), np.zeros((1, 1, 2)))
except Exception:
    _sosfilt = None


def filtrar(sos, x, z):
    """Filtro em cascata que continua de onde parou. z guarda onde e muda aqui mesmo."""
    if _sosfilt is None:
        y, z[:] = sosfilt(sos, x, zi=z)
        return y
    y = np.array(x, np.float64, ndmin=2)
    _sosfilt(sos, y, z[None])
    return y[0]

N = 1024            # janela de analise (so olha para tras, por isso nao atrasa)
TAPS = 192          # tamanho do filtro que limpa a voz


class Foco:
    """Separa quem canta, colado no microfone, de quem conversa na sala.

    Aprende a forca da voz de quem canta e desconfia do que chega bem mais fraco. Fora da hora de cantar, desconfia mais.
    """
    PASSA, FORA = 16.0, 9.0         # quantos dB abaixo da voz de quem canta ainda vale, na hora de cantar e fora dela

    def __init__(self, voz=None):
        self.voz = voz              # dB de quem canta; None enquanto nao se sabe
        self.lista = collections.deque(maxlen=150)      # 7,5 s de canto
        self.soma, self.n, self.t = 0.0, 0, 0.0

    def ouvir(self, forca, dt, cantando):
        """forca: potencia da voz neste instante."""
        if not cantando:
            return
        self.soma += forca * dt
        self.t += dt
        if self.t < 0.05:
            return
        db = 10 * np.log10(self.soma / self.t + 1e-12)
        self.soma = self.t = 0.0
        if self.voz is not None and db < self.voz - 25:
            return                  # silencio ou conversa nao ensina nada
        self.lista.append(db)
        self.n += 1
        if self.n % 10 == 0 and len(self.lista) >= 40:
            nova = float(np.percentile(self.lista, 75))
            # sobe na hora; desce devagar, para uma parte suave nao abrir a porta para a sala
            self.voz = nova if self.voz is None or nova > self.voz else self.voz + (nova - self.voz) * 0.12

    def corte(self, cantando):
        """Potencia abaixo da qual nao e quem canta. 0 enquanto nao se sabe."""
        return 0.0 if self.voz is None else 10 ** ((self.voz - (self.PASSA if cantando else self.FORA)) / 10)


class Microfone:
    """Do microfone para a caixa.

    1. corta graves de sopro e batida; 2. mede, em cada faixa de som, quanto do que a caixa toca chega ao microfone, e
    abaixa so esse tanto; 3. abaixa o chiado de fundo; 4. nas faixas em que o som ficaria dando a volta (microfonia),
    segura o volume; 5. fecha suave quando ninguem canta; 6. desloca a voz alguns Hz, para o som da caixa nao se somar
    a ele mesmo. O caminho caixa-microfone muda a cada movimento da mao, por isso nada aqui depende de saber a forma
    exata dele, so a forca.
    """
    A = (0.6923878, 0.9360654322959, 0.9882295226860, 0.9987488452737)
    B = (0.4021921162426, 0.8561710882420, 0.9722909545651, 0.9952884791278)
    FAIXAS = 26
    CHAO = 0.07         # o que resta de uma faixa so com ruido; tirar tudo deixa a voz com som de agua

    def __init__(self, taxa, q, desvio_hz=5.0, juntos=1, caixa=None, impar=False):
        """juntos: quantos microfones estao abertos na mesma caixa. caixa: outro microfone, que ja ouviu o que ela tocou."""
        self.caixa = caixa
        self.juntos = juntos
        # bloco pequeno, ou coral grande: a parte pesada e feita um bloco sim, um nao, metade dos microfones em cada um
        self.reveza = q < 200 or juntos > 4
        self.tocas = collections.deque(maxlen=max(1, int(0.07 * taxa / (q * (2 if self.reveza else 1)))))
        self.taxa, self.q, self.desvio = taxa, q, desvio_hz
        self.sos = butter(2, 100, "highpass", fs=taxa, output="sos")
        self.zs = np.zeros((self.sos.shape[0], 2))
        # os passa-tudo em cascata numa chamada so: com varios microfones, cada chamada pesa
        self.sa, self.sb = (np.array([[c * c, 0, -1, 1, 0, -c * c] for c in x]) for x in (self.A, self.B))
        self.za, self.zb = np.zeros((len(self.A), 2)), np.zeros((len(self.B), 2))
        self.ultimo = self.fase = self.porta = 0.0
        self.buf, self.saiu, self.musica = np.zeros(N + q), np.zeros(N + q), np.zeros(N + q)
        t = np.arange(N) / N                    # janela inclinada para o som mais novo: reage rapido
        self.janela = np.where(t < 0.8, np.sin(np.pi / 2 * t / 0.8) ** 2, np.cos(np.pi / 2 * (t - 0.8) / 0.2) ** 2)
        self.norma = 1 / (self.janela ** 2).sum()
        f = np.fft.rfftfreq(N, 1 / taxa)
        self.freq = f
        mel = lambda x: 2595 * np.log10(1 + x / 700)
        pos = np.clip((mel(f) - mel(80)) / (mel(min(20000, taxa / 2)) - mel(80)) * (self.FAIXAS - 1), 0, self.FAIXAS - 1)
        a = pos.astype(int)
        self.mapa = np.zeros((self.FAIXAS, len(f)))
        self.mapa[a, np.arange(len(f))] = 1 - (pos - a)
        self.mapa[np.minimum(a + 1, self.FAIXAS - 1), np.arange(len(f))] += pos - a
        self.volta = self.mapa.T.copy()         # de faixas para frequencias
        self.soma = self.mapa.sum(axis=1)
        self.p, self.toca, self.toca_mus = (np.zeros(self.FAIXAS) for _ in range(3))
        self.vaza = np.full(self.FAIXAS, 1.0)   # quanto do que a caixa toca chega aqui, em potencia
        self.medida = np.zeros(self.FAIXAS, bool)       # faixas em que a caixa ja tocou algo para medir
        self.lento = np.zeros(self.FAIXAS)
        self.g = np.full(self.FAIXAS, self.CHAO)
        self.piso = np.full(self.FAIXAS, 1e-9)
        self.acum, self.na = np.zeros(self.FAIXAS), 0
        self.minimos = collections.deque(maxlen=16)
        self.minimo, self.nm = np.full(self.FAIXAS, 1e9), 0
        self.filtro = np.zeros(TAPS)
        self.filtro[0] = 1
        self.antigo, self.rabo = self.filtro, np.zeros(TAPS - 1)
        self.salto, self.aberta = impar and self.reveza, 0.0
        voz = (f > 150) & (f < 5000)
        self.fv = self.mapa[:, voz].sum(axis=1) > 0
        self.espera, self.fala = 0.0, False
        self.minha = True           # False quando este som e a voz de outra pessoa, de outro microfone
        self.forca = 0.0
        self.foco = Foco()

    def tocou(self, y, musica=None):
        """O bloco que acabou de sair na caixa, e a parte dele que e so musica."""
        if self.caixa:
            return
        q = self.q
        self.saiu[:-q] = self.saiu[q:].copy()
        self.saiu[-q:] = y
        self.musica[:-q] = self.musica[q:].copy()
        self.musica[-q:] = y if musica is None else musica

    def _minimo_de_fase(self, g):
        """Filtro curto com esse ganho por frequencia e sem atraso."""
        c = np.fft.irfft(np.log(g))
        c[1:N // 2] *= 2
        c[N // 2 + 1:] = 0
        return np.fft.irfft(np.exp(np.fft.rfft(c)))[:TAPS]

    def processar(self, x, volume, pc=1.0, cantando=True):
        """volume: do microfone para a soma; pc: o que ainda vem depois (volume do PC); cantando: e hora de cantar."""
        q, dt = self.q, self.q / self.taxa
        x = filtrar(self.sos, x, self.zs)
        self.buf[:-q] = self.buf[q:].copy()
        self.buf[-q:] = x
        self.salto = not self.salto and self.reveza
        if not self.salto:
            self._analisar(volume * pc, dt * (2 if self.reveza else 1), cantando)
        cheio = np.concatenate([self.rabo, x])
        self.rabo = cheio[-(TAPS - 1):]
        r = np.linspace(0, 1, q)
        x = np.convolve(cheio, self.filtro, "valid")
        if self.antigo is not self.filtro:
            x = np.convolve(cheio, self.antigo, "valid") * (1 - r) + x * r
            self.antigo = self.filtro
        self.limpa = x                          # a voz tratada, antes da porta: a nota e medida nela
        nova = self.porta + float(np.clip(self.aberta - self.porta, -dt / 0.15, dt / 0.004))
        if not nova and not self.porta:         # porta fechada: nada sai daqui, nem precisa de conta
            self.za[:], self.zb[:], self.ultimo = 0, 0, 0.0
            return np.zeros(q, np.float32)
        x = x * np.linspace(self.porta, nova, q)
        self.porta = nova
        a, b = filtrar(self.sa, x, self.za), filtrar(self.sb, x, self.zb)
        a, self.ultimo = np.concatenate(([self.ultimo], a[:-1])), float(a[-1])
        f = self.fase + 2 * np.pi * self.desvio * np.arange(q) / self.taxa
        self.fase = (self.fase + 2 * np.pi * self.desvio * q / self.taxa) % (2 * np.pi)
        return ((a * np.cos(f) + b * np.sin(f)) * volume).astype(np.float32)

    def _faixas(self, buf):
        esp = np.abs(np.fft.rfft(buf[-N:] * self.janela)) ** 2 * self.norma
        return self.mapa @ esp / self.soma

    def _analisar(self, volume, dt, cantando):
        """Olha os ultimos 20 ms e decide o filtro e a porta. volume: do microfone ate a caixa, contando o do PC."""
        p = self._faixas(self.buf)
        self.p += (p - self.p) * (1 - np.exp(-dt / np.where(p > self.p, 0.003, 0.02)))
        # o que a caixa tocou agora ha pouco: o maior dos ultimos instantes, porque o atraso e o eco da sala variam
        if self.caixa:
            self.toca, self.toca_mus = self.caixa.toca, self.caixa.toca_mus
        else:
            self.toca = np.maximum(self._faixas(self.saiu), self.toca * np.exp(-dt / 0.07))
            self.toca_mus = np.maximum(self._faixas(self.musica), self.toca_mus * np.exp(-dt / 0.07))
        # vazamento de cada faixa: o menor valor de microfone/caixa. Desce na hora, sobe devagar (a voz nao engana)
        self.lento += (p - self.lento) * (1 - np.exp(-dt / 0.04))
        toca = self.toca
        if self.juntos > 1:     # a voz do outro sai da caixa antes de chegar aqui: so vale o que ja tocava faz um tempo
            self.tocas.append(toca)
        if self.juntos > 1 and self.nm > 50:        # nos primeiros 3 s, aprender rapido vale mais
            toca = np.min(self.tocas, axis=0)
        ha = toca > 1e-7
        razao = self.lento[ha] / toca[ha]
        v = self.vaza[ha]
        self.medida |= ha
        self.vaza[ha] = np.where(razao < v, v + (razao - v) * (1 - np.exp(-dt / 0.05)), np.minimum(v * 10 ** (dt * 0.12), 30))
        # so a musica conta como intrusa: a propria voz saindo na caixa nao pode calar quem canta
        volta = 5.0 * self.vaza * self.toca_mus
        # chiado de fundo: o menor nivel de cada faixa nos ultimos segundos
        self.acum += p
        self.na += 1
        if self.na * dt >= 0.06:
            self.minimo = np.minimum(self.minimo, self.acum / self.na)
            self.acum, self.na = np.zeros(self.FAIXAS), 0
            self.nm += 1
            if self.nm % 8 == 0:
                self.minimos.append(self.minimo)
                self.minimo = np.full(self.FAIXAS, 1e9)
            menor = np.min([*self.minimos, self.minimo], axis=0)
            self.piso = np.clip(menor * 2.0, 1e-10, 1e-4)
        ruido = self.piso + volta
        alvo = np.clip(1.1 - 1.5 * ruido / (self.p + 1e-12), self.CHAO, 1)
        self.g += (alvo - self.g) * (1 - np.exp(-dt / np.where(alvo > self.g, 0.004, 0.06)))
        # porta: abre com voz, aguenta entre as palavras e fecha suave
        forca, fundo = self.p[self.fv].sum(), ruido[self.fv].sum()
        abre = forca > 2.5 * fundo and forca > 2e-7
        self.forca = forca
        # para a nota vale tambem a voz mais fraca: ali nao ha risco de apito
        self.fala = self.minha and forca > 1.9 * fundo and forca > max(2e-7, 0.25 * self.foco.corte(cantando))
        abre = abre and self.minha
        if abre:
            self.foco.ouvir(forca, dt, cantando)
        # fim de silaba fraco nao fecha: depois de abrir, aguenta 6 dB a menos
        abre = abre and forca > self.foco.corte(cantando) * (0.35 if self.porta > 0.5 else 1)
        self.espera = (0.22 if cantando else 0.12) if abre else self.espera - dt
        self.aberta = 1.0 if self.espera > 0 else 0.0
        # quanto a voz pode subir em cada faixa sem ficar dando a volta
        vaza = np.where(self.medida, self.vaza, 0.05)
        seguro = 0.35 * min(1.0, 2 / self.juntos) / (np.sqrt(vaza * 4) * volume + 1e-9)
        ganho = self.volta @ (self.g * np.clip(seguro, 0.05, 1))
        self.filtro = self._minimo_de_fase(np.maximum(ganho, 1e-3))


class Vizinhos:
    """Varios microfones na mesma sala: descobre se o som de um e so a voz de quem canta no outro.

    Aprende quanto da voz de cada pessoa chega ao microfone das outras (perto do menor valor visto) e so aceita o que
    passa bem disso. O aprendizado tem limite: quando os dois cantam juntos por muito tempo, um nao pode calar o outro.
    """
    COMECO, MENOR, MAIOR, SOBRA = 0.04, 0.01, 0.04, 6.0       # em potencia

    def __init__(self, n):
        self.n = n
        self.forca = np.zeros(n)
        self.pico = np.zeros(n)
        self.passa = np.full((n, n), self.COMECO)

    def ouvir(self, forcas, dt):
        """forcas: potencia da voz em cada microfone. Devolve, para cada um, se ha voz propria ali."""
        self.forca += (np.asarray(forcas) - self.forca) * (1 - np.exp(-dt / 0.05))
        # a voz pode chegar depois no outro microfone (camera atrasa): vale o maior dos ultimos instantes
        self.pico = np.maximum(self.forca, self.pico * np.exp(-dt / 0.12))
        meu = np.ones(self.n, bool)
        for b in range(self.n):
            for a in range(self.n):
                if a == b or self.pico[a] < 1e-5:
                    continue
                razao, c = self.forca[b] / self.pico[a], self.passa[b, a]
                c = c + (razao - c) * (1 - np.exp(-dt / 0.3)) if razao < c else c * 10 ** (dt * 0.01)
                self.passa[b, a] = min(self.MAIOR, max(self.MENOR, c))
                if self.forca[b] < self.SOBRA * self.passa[b, a] * self.pico[a]:
                    meu[b] = False
        return meu


class Partilha:
    """Varios microfones abertos: divide o volume entre eles conforme quem esta cantando, como uma mesa de som automatica.

    Dois celulares lado a lado pegam a mesma voz, cada um com o seu atraso. Somados inteiros, a voz sai dobrada e a volta
    caixa-microfone fica mais forte: e dai que nasce a microfonia. Aqui a soma vale sempre um microfone aberto so. Quem
    canta fica com quase tudo; dois cantando igual dividem. Nao mexe na nota, que e medida antes.
    """
    EXPOENTE = 0.7          # 0,5 so segura a potencia; 1 faria a voz mais fraca de um dueto sumir

    def __init__(self, n):
        self.p, self.g = np.zeros(n), np.full(n, 1.0 / n ** 0.5)

    def dividir(self, forcas, dt):
        """forcas: potencia da voz que cada microfone esta deixando passar. Devolve o volume de cada um, antes e agora."""
        f = np.asarray(forcas, float)
        self.p = np.where(f > self.p, self.p + (f - self.p) * (1 - np.exp(-dt / 0.01)), self.p * np.exp(-dt / 0.25))
        antes, total = self.g, self.p.sum()
        if total > 1e-8:
            alvo = (self.p / total) ** self.EXPOENTE
            self.g = antes + (alvo - antes) * (1 - np.exp(-dt / np.where(alvo > antes, 0.015, 0.06)))
        return antes, self.g


class Limitador:
    """Segura o pico da soma de voz e musica: o ganho desliza dentro do bloco (nunca salta) e o que ainda passar e dobrado."""

    def __init__(self, taxa, teto=0.95):
        self.taxa, self.teto, self.g = taxa, teto, 1.0

    def processar(self, y):
        pico = float(np.abs(y).max()) if len(y) else 0.0
        alvo = min(1.0, self.teto / pico) if pico > 0 else 1.0
        novo = alvo if alvo < self.g else self.g + (alvo - self.g) * (1 - np.exp(-len(y) / self.taxa / 0.25))
        self.rampa = np.linspace(self.g, novo, len(y), dtype=np.float32)
        self.g = novo
        y = y * (self.rampa[:, None] if y.ndim > 1 else self.rampa)
        joelho = 0.8
        a = np.abs(y)
        if pico * self.rampa.max() > joelho:        # curva suave de 0,8 ate o teto
            f = self.teto - joelho
            y = np.where(a > joelho, np.sign(y) * (joelho + f * np.tanh((a - joelho) / f)), y).astype(np.float32)
        return y
