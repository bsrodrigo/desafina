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


class Apito:
    """Percebe a microfonia no comeco e confirma antes de cortar.

    Um som quase de uma nota so, parado, e suspeito: pode ser a sala apitando, ou alguem segurando uma nota. Na duvida, baixa
    um pouco so aquela faixa e olha o microfone. Se o som cai junto, vinha da caixa: e apito. Se continua igual, e gente.
    """
    TEMPO, PROVA, BAIXA = 0.09, 0.28, 0.35
    LEVE = 0.6
    DUVIDA = 0.45       # onde a sala mal devolve som, so desconfia do que fica parado bem mais do que uma nota cantada

    def __init__(self, freq, mapa):
        self.a, self.b = np.searchsorted(freq, (180, 9000))
        self.mapa = mapa > 0
        n = len(mapa)
        self.ha = np.zeros(len(freq))           # ha quanto tempo cada frequencia esta suspeita
        self.firme = np.zeros(len(freq))        # ha quanto tempo cada frequencia esta entre as mais fortes, sem sair do lugar
        self.g = np.ones(n)                     # quanto baixar cada faixa agora, so para a prova
        self.t, self.livre = np.full(n, -1.0), np.zeros(n)      # inicio da prova, e quanto falta para poder suspeitar de novo
        self.quase = np.zeros(n)                # caiu uma vez: pode ter sido a nota que acabou bem na hora. O apito volta logo
        self.p0, self.s0, self.vezes, self.f0 = np.zeros(n), np.zeros(n), np.zeros(n, int), np.zeros(n)

    def _suspeitas(self, esp, dt, cortado, facil):
        e = esp.copy()
        e[:self.a] = e[self.b:] = 0
        k1 = int(e.argmax())
        m1, achou = e[k1], []
        fortes = e > max(1e-5, m1 / 20)
        self.firme = np.where(fortes, self.firme + dt, np.maximum(0, self.firme - 3 * dt))
        parado = int((e * (self.firme > np.where(facil, 0.5, 1.2))).argmax())
        if m1 > 1e-5:
            e[max(0, k1 - 5):k1 + 6] = 0
            k2 = int(e.argmax())
            m2 = e[k2]
            if m2 < m1 / 60 or cortado:
                achou = [k1]
            else:                       # duas de uma vez, que nao sejam harmonicos uma da outra
                x = max(k1, k2) / min(k1, k2)
                e[max(0, k2 - 5):k2 + 6] = 0
                if abs(x - round(x)) > 0.07 and abs(2 * x - round(2 * x)) > 0.07 and e.max() < m2 / 60:
                    achou = [k1, k2]
        agora = np.zeros(len(esp), bool)
        for k in achou:
            agora[k - 1:k + 2] = True
        self.ha = np.where(agora, self.ha + dt, np.maximum(0, self.ha - dt))
        # apito de varias notas ao mesmo tempo: nenhuma manda sozinha, mas todas ficam paradas, o que a voz nao faz
        l = [k for k in achou if self.ha[k] > (self.TEMPO if facil[k] else self.DUVIDA)]
        return l or ([parado] if parado else [])

    def ouvir(self, esp, p, sai, dt, cortado=False, facil=None):
        """facil: as frequencias em que a sala devolve som o bastante para apitar. cortado: o som chega achatado, de tao forte. esp: potencia em cada frequencia do microfone; p e sai: por faixa, o microfone e a caixa agora. Devolve as faixas apitando."""
        for k in self._suspeitas(esp, dt, cortado, np.ones(len(esp), bool) if facil is None else facil):
            novas = self.mapa[:, k] & (self.t < 0) & (self.livre <= 0)
            self.t[novas], self.g[novas], self.vezes[novas] = 0.0, self.BAIXA if facil is None or facil[k] else self.LEVE, 0 if facil is None or facil[k] else 3
            self.p0[novas], self.s0[novas] = p[novas], sai[novas]
            self.f0[novas] = p[~novas].sum()
        self.livre -= dt
        self.quase = np.maximum(0, self.quase - dt)
        self.g[(self.t < 0) & (self.quase <= 0)] = 1.0
        self.livre[p < self.p0 * 0.1] = 0       # a nota acabou: a proxima e outra historia
        em = self.t >= 0
        if not em.any():
            return em
        self.t[em] += dt
        certeza = em & (self.t > self.PROVA)
        caiu = certeza & (p < self.p0 * 0.25)
        # a nota acabou: caiu tudo junto, e nao so a faixa que se baixou. Isso nao prova nada
        acabou_nota = caiu & (p[~em].sum() < self.f0 * 0.3)
        caiu &= ~acabou_nota
        # nem a caixa baixou: o apito esta tao forte que o limitador e quem manda. Baixa mais e olha de novo
        cheia = certeza & ~caiu & (sai > self.s0 * 0.3) & (self.vezes < 3)
        self.g[cheia] *= self.BAIXA
        self.t[cheia] = 0.0
        self.vezes[cheia] += 1
        gente = certeza & ~caiu & ~cheia
        self.livre[gente] = 2.5
        acabou = caiu | gente | acabou_nota
        self.g[acabou], self.t[acabou] = 1.0, -1.0
        if caiu.any():
            q = self.quase > 0
            q[1:] |= q[:-1].copy()
            q[:-1] |= self.quase[1:] > 0
            certo = caiu & q
            self.quase[caiu], self.g[caiu] = 1.2, 0.6
            self.quase[certo], self.g[certo] = 0, 1.0
            return certo
        return caiu


class Sala:
    """Quanto do som da caixa chega neste microfone, medido com a musica, mesmo com gente cantando.

    A musica que sai e conhecida e a voz nao anda junto com ela: a parte do microfone que sobe e desce com a musica veio da
    caixa. O atraso ate aqui nao e conhecido (o celular atrasa mais), entao varios sao medidos e vale o que mais combina.
    """
    ATRASOS, PASSO, MEMORIA = 9, 0.04, 0.8

    def __init__(self, faixas, dt):
        self.passo = max(1, int(round(self.PASSO / dt)))
        self.musicas = collections.deque(maxlen=self.ATRASOS * self.passo)
        self.a = 1 - np.exp(-dt / self.MEMORIA)
        self.mx, self.vx, self.c = (np.zeros((self.ATRASOS, faixas)) for _ in range(3))
        self.my, self.vy = np.zeros(faixas), np.zeros(faixas)
        self.n, self.dt = 0.0, dt

    def esquecer(self):
        """Apitou: o que se mediu ate aqui esta sujo do apito."""
        for x in (self.mx, self.vx, self.c, self.my, self.vy):
            x[:] = 0
        self.n = 0.0

    def ouvir(self, p, musica):
        """p: potencia por faixa no microfone; musica: a que sai agora. Devolve (quanto chega, da para confiar) por faixa."""
        self.musicas.append(musica)
        if len(self.musicas) < self.musicas.maxlen:
            return None
        x = np.array([self.musicas[-1 - k * self.passo] for k in range(self.ATRASOS)])
        self.n += self.dt
        a = max(self.a, self.dt / self.n)           # no comeco, media simples do que ja veio
        dx, dy = x - self.mx, p - self.my
        self.mx += a * dx
        self.my += a * dy
        k = 1 - a
        self.vx = k * (self.vx + a * dx * dx)
        self.vy = k * (self.vy + a * dy * dy)
        self.c = k * (self.c + a * dx * dy)
        if self.n < 0.6:
            return None
        r = self.c / np.sqrt(self.vx * self.vy + 1e-24)
        q = int(np.maximum(r, 0).sum(axis=1).argmax())
        return self.c[q] / (self.vx[q] + 1e-18), (r[q] > 0.6) & (self.vx[q] > 1e-14)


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
    CONFIA = 0.16       # -8 dB
    FOLGA = 0.3         # 7 dB: a mao pode ter acabado de chegar perto da caixa
    LACO = 0.5          # quanto do som pode dar a volta. Com o desvio de alguns Hz, 1 ja seria o apito
    CHAO = 0.07         # o que resta de uma faixa so com ruido; tirar tudo deixa a voz com som de agua

    def __init__(self, taxa, q, desvio_hz=5.0, juntos=1, caixa=None, impar=False):
        """juntos: quantos microfones estao abertos na mesma caixa. caixa: outro microfone, que ja ouviu o que ela tocou."""
        self.caixa = caixa
        self.juntos = juntos
        # bloco pequeno, ou mais de um microfone: a parte pesada e feita um bloco sim, um nao, metade dos microfones em cada um
        self.reveza = q < 200 or juntos > 1 and q < 600
        # o que a caixa tocou no ultimo quarto de segundo: a voz do celular chega aqui bem depois de sair dela
        self.perto = max(1, int(0.07 * taxa / (q * (2 if self.reveza else 1))))
        self.tocas = collections.deque(maxlen=max(1, int(0.25 * taxa / (q * (2 if self.reveza else 1)))))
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
        self.sai = np.zeros(self.FAIXAS)
        self.vaza_mus, self.vaza = np.full(self.FAIXAS, 1.0), np.full(self.FAIXAS, 0.1)   # quanto do que a caixa toca chega aqui, em potencia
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
        self.apito, self.freio, self.apitos = Apito(f, self.mapa), 1.0, 0
        self.sala, self.mus = Sala(self.FAIXAS, q * (2 if self.reveza else 1) / taxa), np.zeros(self.FAIXAS)
        self.faz, self.eco, self.eco_ganho = 0.0, None, 1.0
        self.sabe = self.facil = None
        self.cortado, self.pena, self.antes = False, np.zeros(self.FAIXAS), np.zeros(self.FAIXAS)

    def apitando(self):
        """Frequencias sob suspeita de apito agora, na conta do cancelador de eco. None se nenhuma."""
        a = self.apito
        em = (a.t >= 0) | (self.pena > 1.7)
        if not em.any() or self.eco is None:
            return None
        k = np.minimum((np.arange(self.q + 1) * (len(self.freq) - 1) / self.q).round().astype(int), len(self.freq) - 1)
        return (self.mapa[em][:, k] > 0.3).any(axis=0)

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
        pico = float(np.abs(x).max())
        self.cortado = pico > 0.05 and float(np.sqrt((x ** 2).mean())) > 0.76 * pico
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
        return self.mapa @ self._espectro(buf) / self.soma

    def _espectro(self, buf):
        return np.abs(np.fft.rfft(buf[-N:] * self.janela)) ** 2 * self.norma

    def _medir(self, vaza, toca, dt, sobe):
        """O menor valor de microfone/caixa em cada faixa. Desce na hora, sobe devagar: a voz de quem canta nao engana."""
        ha = toca > 1e-7
        razao, v = self.lento[ha] / toca[ha], vaza[ha]
        vaza[ha] = np.where(razao < v, v + (razao - v) * (1 - np.exp(-dt / 0.05)), np.minimum(v * 10 ** (dt * sobe), 30))
        return ha

    def _conhecer(self, dt, volume):
        """O que o cancelador de eco ja sabe da sala: quanto da caixa chega aqui, em cada frequencia, em potencia.

        Uma nota cantada, limpa e firme, se parece muito com um apito. Onde a sala nem chega perto de apitar, e gente."""
        if self.eco is None or self.eco.sabe < 2.5:         # ainda nao ouviu musica o bastante
            self.sabe = self.facil = None
            return
        x = np.arange(len(self.freq)) / (len(self.freq) - 1)
        e = np.interp(x, np.arange(self.q + 1) / self.q, self.eco.quanto()) * self.eco_ganho
        faixas = self.mapa @ e / self.soma
        self.sabe = np.maximum(faixas, 0.2 * np.median(faixas))         # onde a musica nao toca, vale um pouco do resto
        self.facil = np.maximum(e, self.volta @ self.sabe) * volume ** 2 * self.FOLGA > 1

    def _analisar(self, volume, dt, cantando):
        """Olha os ultimos 20 ms e decide o filtro e a porta. volume: do microfone ate a caixa, contando o do PC."""
        self._conhecer(dt, volume)
        esp = self._espectro(self.buf)
        p = self.mapa @ esp / self.soma
        self.p += (p - self.p) * (1 - np.exp(-dt / np.where(p > self.p, 0.003, 0.02)))
        # o que a caixa tocou agora ha pouco: o maior dos ultimos instantes, porque o atraso e o eco da sala variam
        if self.caixa:
            self.toca, self.toca_mus = self.caixa.toca, self.caixa.toca_mus
        else:
            self.sai = self._faixas(self.saiu)
            self.toca = np.maximum(self.sai, self.toca * np.exp(-dt / 0.07))
            self.mus = self._faixas(self.musica)
            self.toca_mus = np.maximum(self.mus, self.toca_mus * np.exp(-dt / 0.07))
        # vazamento de cada faixa: o menor valor de microfone/caixa. Desce na hora, sobe devagar (a voz nao engana),
        # e mais devagar ainda com alguem cantando: a mao que se mexe e com o detector de apito
        self.lento += (p - self.lento) * (1 - np.exp(-dt / 0.04))
        # duas medidas do mesmo caminho. Uma e rapida e diz quanto da musica descontar da voz. A outra, prudente, diz quanto a voz
        # pode subir: so vale o que ja tocava faz um quarto de segundo, porque o som do celular chega atrasado, e sem isso cada
        # batida da musica parecia nao chegar ao microfone, e a sala parecia mais segura do que e
        self.tocas.append(self.toca)
        l = list(self.tocas)
        perto = np.min(l[-self.perto:], axis=0) if self.juntos > 1 and self.nm > 50 else self.toca       # a voz do outro sai antes na caixa
        self._medir(self.vaza_mus, perto, dt, 0.12)
        # com alguem cantando sobe mais devagar ainda: a mao que se mexe e com o detector de apito
        ha = self._medir(self.vaza, np.min(l, axis=0), dt, 0.03 if self.aberta else 0.12)
        self.medida |= ha
        sai = (self.caixa or self).sai
        # apitando, o que chega ao microfone e so a caixa: agora se sabe quanto dela volta nesta frequencia. O corte vem disso,
        # e se foi engano a propria medida se corrige assim que a nota acaba
        fx = self.apito.ouvir(esp, p, sai, dt, self.cortado, self.facil)
        if fx.any():
            real = self.apito.p0[fx] / np.maximum(self.apito.s0[fx], 1e-7)
            # corta na hora, mas so por 2 s: ate la a musica ja contou quanto da caixa chega aqui de verdade
            novas = fx & (self.pena <= 0)
            self.antes[novas] = self.vaza[novas]
            self.pena[fx] = 2.0
            self.sala.esquecer()
            self.vaza[fx], self.medida[fx] = np.minimum(100, np.maximum(self.vaza[fx], real) * 1.4), True
            self.apitos += 1
            self.faz += 1
            if self.faz > 2.6 and (self.facil is None or self.facil[(self.mapa[fx] > 0).any(axis=0)].any()):          # um atras do outro: segura tudo por um instante, para a sala calar e dar para medir
                self.freio, self.faz = 0.25, 0.0
        self.faz *= np.exp(-dt / 1.5)
        chega = self.sala.ouvir(p, (self.caixa or self).mus)
        if chega is not None and chega[1].any():
            quanto, bom = chega
            # a mao aproximou o microfone da caixa: sobe em todas as faixas, tambem nas que a musica nao tem agora
            sobe = float(np.median(quanto[bom] / np.maximum(np.where(self.pena > 0, self.antes, self.vaza)[bom], 1e-6)))
            if sobe > 1.6 and bom.sum() >= 3:
                self.vaza = np.minimum(30, self.vaza * min(sobe, 1.25))
                self.antes = np.minimum(30, self.antes * min(sobe, 1.25))
            self.vaza[bom] = np.maximum(self.vaza[bom], np.minimum(quanto[bom], 30))
            self.antes[bom] = np.maximum(self.antes[bom], np.minimum(quanto[bom], 30))
            self.vaza_mus[bom] = np.maximum(self.vaza_mus[bom], np.minimum(quanto[bom], 30))
            self.medida |= bom
        passou = (self.pena > 0) & (self.pena <= dt)
        self.vaza[passou] = np.minimum(self.vaza[passou], self.antes[passou])
        self.pena -= dt
        self.freio = min(1.0, self.freio * 10 ** (dt * 0.3))
        # so a musica conta como intrusa: a propria voz saindo na caixa nao pode calar quem canta
        volta = 5.0 * self.vaza_mus * self.toca_mus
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
        self.fala = forca > 1.9 * fundo and forca > max(2e-7, 0.25 * self.foco.corte(cantando))
        abre = abre and self.minha
        if abre:
            self.foco.ouvir(forca, dt, cantando)
        # fim de silaba fraco nao fecha: depois de abrir, aguenta 6 dB a menos
        abre = abre and forca > self.foco.corte(cantando) * (0.35 if self.porta > 0.5 else 1)
        self.espera = (0.22 if cantando else 0.12) if abre else self.espera - dt
        self.aberta = 1.0 if self.espera > 0 else 0.0
        # quanto a voz pode subir em cada faixa sem ficar dando a volta
        vaza = np.where(self.medida, self.vaza, 0.05)
        if self.sabe is not None:       # o eco que ja se apaga pode voltar se a mao mexer: so confia em parte disso. E nada passa muito dele
            teto = np.where((self.pena > 0) & (self.mapa @ self.facil > 0), 100.0, self.sabe)
            vaza = np.clip(vaza, self.sabe * self.CONFIA, np.maximum(teto, 1e-6))
        seguro = self.LACO / (np.sqrt(vaza * 4) * volume + 1e-9)
        ganho = self.volta @ (self.g * np.clip(seguro, 0.02, 1) * self.apito.g) * self.freio
        self.filtro = self._minimo_de_fase(np.maximum(ganho, 1e-3))


class Vizinhos:
    """Varios microfones na mesma sala: descobre se o som de um e so a voz de quem canta no outro.

    Aprende quanto da voz de cada pessoa chega ao microfone das outras (perto do menor valor visto) e so aceita o que
    passa bem disso. So cala o que chega muito fraco (13 dB abaixo): quem canta baixo do lado de alguem que canta alto
    continua no som, e a Partilha ja tira da caixa a voz repetida. Quem pontua o que e outra conta (motor.DeQuem).
    """
    COMECO, MENOR, MAIOR, SOBRA = 0.006, 0.003, 0.008, 6.0       # em potencia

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
