"""Encaixa a letra certa na voz, letra por letra (alinhamento forcado). Nunca inventa texto.

O modelo da, a cada 20 ms, a chance de cada letra do alfabeto estar sendo cantada. Com a letra da musica em maos,
procura-se o melhor caminho: quando cada caractere comeca e termina.
"""
import os
import tarfile
import unicodedata

import numpy as np

from .separar import baixar

PASSO = 0.02
VAZIO, ESPACO = 0, 4
PULAR = 30.0        # custo de deixar um verso inteiro sem cantar
SOLTO = 1.6         # custo por quadro de som que nao esta na letra


NOME = "sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-int8-2025-11-12"
ENDERECO = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NOME}.tar.bz2"
SHA256 = "cdcd0559c7c73efed54209a926e321afc914d046c5fdbf3665f00dc78180e5ed"
TAMANHO = 292571207
TAXA = 16000
TRECHO, SOBRA = 20, 2       # analisa de 20 em 20 s, com 2 s de sobra de cada lado
PECAS = ("model.int8.onnx", "tokens.txt")


def garantir(pasta, avisar=lambda p: None):
    """Baixa o modelo na primeira vez (cerca de 290 MB)."""
    destino = pasta / "alinhador"
    if all((destino / p).exists() for p in PECAS):
        return destino
    pacote = baixar(ENDERECO, pasta / "alinhador.tar.bz2", SHA256, TAMANHO, lambda p: avisar(p * 0.95))
    destino.mkdir(exist_ok=True)
    with tarfile.open(pacote) as t:
        for m in t:
            nome = os.path.basename(m.name)
            if m.isfile() and nome in PECAS:
                with t.extractfile(m) as de, open(destino / (nome + ".parcial"), "wb") as para:
                    while pedaco := de.read(1 << 20):
                        para.write(pedaco)
                os.replace(destino / (nome + ".parcial"), destino / nome)
    pacote.unlink()
    avisar(1)
    return destino


def chances(x, modelo, avisar=lambda p: None, nucleos=None, solo=None, rapido=False, antes=None):
    """x: voz mono a 16 kHz; solo: so a voz principal. Devolve a chance (log) de cada letra a cada 20 ms,
    (quadros, 27), o alfabeto e as palavras ouvidas [[palavra, inicio, fim, certeza]].

    As vezes o modelo desiste de um pedaco inteiro (grito, coral, eco) e nao ouve letra nenhuma. Onde ha voz e quase
    nenhuma letra, tenta de novo com outros recortes e so com a voz principal, e fica com a leitura que ouviu mais.
    rapido: so a primeira leitura. antes: (chances, escuta) de uma leitura rapida ja feita, para seguir dela.
    Devolve tambem a escuta crua, por quadro.
    """
    import onnxruntime as ort
    with open(modelo / "tokens.txt", encoding="utf-8") as f:
        simbolos = [ln.rstrip("\n").rsplit(" ", 1)[0] for ln in f]
    alfabeto = Alfabeto(simbolos)
    op = ort.SessionOptions()
    op.intra_op_num_threads = nucleos or max(1, (os.cpu_count() or 2) // 2)
    op.add_session_config_entry("session.intra_op.allow_spinning", "0")
    rede = ort.InferenceSession(str(modelo / "model.int8.onnx"), op, providers=["CPUExecutionProvider"])
    por_s, total = int(1 / PASSO), int(np.ceil(len(x) / TAXA / PASSO))

    def ler(som, a, b, sobra):
        """Letras entre os segundos a e b, ouvindo tambem um pouco antes e depois."""
        de = max(0, a - sobra)
        n = min(b * por_s, total) - a * por_s
        saida = np.full((n, 1 + len(alfabeto.letras)), -20, np.float32)
        saida[:, 0] = 0
        ouvido = np.zeros((n, 2), np.float32)            # o simbolo mais provavel e a certeza dele
        p = som[de * TAXA:(b + sobra) * TAXA]
        if len(p) > TAXA // 2 and np.sqrt((p ** 2).mean()) > 1e-4:
            p = (p - p.mean()) / (p.std() + 1e-5)
            z = rede.run(None, {"x": p[None].astype(np.float32)})[0][0]
            z = z - z.max(axis=1, keepdims=True)
            z = z - np.log(np.exp(z).sum(axis=1, keepdims=True))
            q = alfabeto.reduzir(z)[(a - de) * por_s:][:n]
            saida[:len(q)] = q
            z = z[(a - de) * por_s:][:n]
            ouvido[:len(z), 0], ouvido[:len(z), 1] = z.argmax(axis=1), np.exp(z.max(axis=1))
        return saida, ouvido

    fim = int(np.ceil(len(x) / TAXA))
    if antes is not None and len(antes[0]) == total:
        e, ouvido = (np.array(a, np.float32) for a in antes)
    else:
        partes = [ler(x, i, i + TRECHO, SOBRA) for i in _contando(range(0, fim, TRECHO), avisar, 0, 1 if rapido else 0.6)]
        e, ouvido = (np.concatenate(p) for p in zip(*partes))
    if rapido:
        return e, alfabeto, _palavras(ouvido, simbolos), ouvido
    forca = np.sqrt((x[:len(x) // TAXA * TAXA].reshape(-1, TAXA) ** 2).mean(axis=1))
    voz = forca > np.percentile(forca, 95) * 0.1
    quanto = np.zeros(len(e))
    quanto[[t for _, t in ouvir_letras(e, alfabeto)]] = 1
    # pedacos de 5 s com voz e menos de 1 letra por segundo; seguidos, viram um trecho so
    fracos = [i for i in range(0, fim, 5) if voz[i:i + 5].sum() >= 3 and quanto[i * por_s:(i + 5) * por_s].sum() < 5]
    trechos = []
    for i in fracos:
        if trechos and trechos[-1][1] == i:
            trechos[-1][1] = i + 5
        else:
            trechos.append([i, i + 5])
    tentativas = [(som, k, k + tam, sobra, a, b) for a, b in trechos for som in ([solo, x] if solo is not None else [x])
                  for tam, sobra, desvio in ((10, 3, 0), (20, 2, 10), (7, 3, 0)) for k in range(max(0, a - desvio), min(b, fim), tam)]
    melhor = quanto.copy()
    for som, k, ate, sobra, a, b in _contando(tentativas, avisar, 0.6, 1):
        ja = [melhor[i * por_s:(i + 5) * por_s].sum() for i in range(a, b, 5) if k < i + 5 and i < ate]
        if ja and min(ja) >= 12:
            continue                 # este pedaco ja foi bem lido por outra tentativa
        novo, escuta = ler(som, k, min(ate, fim), sobra)
        letras = np.zeros(len(novo))
        letras[[t for _, t in ouvir_letras(novo, alfabeto)]] = 1
        # troca de 5 em 5 s, so onde melhorou
        for i in range(max(a, k), min(b, ate, fim), 5):
            u, v = i * por_s, min((min(i + 5, ate)) * por_s, len(e))
            n = letras[u - k * por_s:v - k * por_s].sum()
            if v > u and n > melhor[u:v].sum() + 2:
                q = slice(u - k * por_s, v - k * por_s)
                e[u:v], melhor[u:v], ouvido[u:v] = novo[q], letras[q], escuta[q]
    avisar(1)
    return e, alfabeto, _palavras(ouvido, simbolos), ouvido


def _palavras(ouvido, simbolos):
    """Junta os simbolos ouvidos em palavras."""
    saida, atual, antes = [], None, 0
    for t, (k, c) in enumerate(ouvido):
        k = int(k)
        if k == ESPACO or (atual and k == VAZIO and t * PASSO - atual[2] > 1.2):
            if atual:
                saida.append(atual)
            atual = None
        elif k != VAZIO and k != antes:
            letra = simbolos[k]
            if len(letra) == 1 and (letra.isalpha() or letra in "'-"):
                atual = atual or ["", t * PASSO, 0, []]
                atual[0] += letra
                atual[3].append(float(c))
        if atual and k not in (VAZIO, ESPACO):
            atual[2] = (t + 1) * PASSO
        antes = k
    if atual:
        saida.append(atual)
    return [[p, round(a, 2), round(b, 2), round(float(np.mean(c)), 2)] for p, a, b, c in saida]


def _contando(itens, avisar, de, ate):
    itens = list(itens)
    for k, x in enumerate(itens):
        yield x
        avisar(de + (ate - de) * (k + 1) / len(itens))


def base(c):
    """Letra sem acento, minuscula."""
    return unicodedata.normalize("NFD", c.lower())[0]


class Alfabeto:
    """Junta as variantes com acento: o cantor nao pronuncia diferente e o modelo as vezes troca."""

    def __init__(self, simbolos=()):
        self.grupos = {c: [] for c in "abcdefghijklmnopqrstuvwxyz"}
        for i, s in enumerate(simbolos):
            if len(s) == 1 and s.isalpha() and "LATIN" in unicodedata.name(s, ""):
                b = base(s)
                if b.isascii():
                    self.grupos[b].append(i)
        self.letras = sorted(self.grupos)
        self.indice = {c: k + 1 for k, c in enumerate(self.letras)}    # 0 e o vazio

    def reduzir(self, logits):
        """(quadros, simbolos) em log -> (quadros, 1 + letras) em log."""
        def soma(ids):
            x = logits[:, ids]
            m = x.max(axis=1, keepdims=True)
            return (m + np.log(np.exp(x - m).sum(axis=1, keepdims=True)))[:, 0]
        return np.stack([soma([VAZIO, ESPACO])] + [soma(self.grupos[c]) for c in self.letras], axis=1)


def _caminho(e, fichas, linha_de, n_linhas, janelas=None, PULAR=PULAR):
    """Viterbi. fichas: indice de cada letra; linha_de: verso de cada letra. Devolve a letra que soa em cada quadro (ou -1).

    Estados: L[k] a letra k; V[k] o vazio depois dela; G[i] o "solto" antes do verso i (som fora da letra ou silencio).
    """
    T, K, N = len(e), len(fichas), n_linhas
    ini = np.searchsorted(linha_de, np.arange(N), "left")
    fim = np.searchsorted(linha_de, np.arange(N), "right") - 1
    solto = np.maximum(e.max(axis=1) - SOLTO, e[:, 0] - 0.001)    # silencio entre versos sai de graca
    repete = np.concatenate([[False], fichas[1:] == fichas[:-1]])
    L, V, G = np.full(K, -1e9), np.full(K, -1e9), np.full(N + 1, -1e9)
    G[0] = 0
    vL, vV = np.zeros((T, K), np.int8), np.zeros((T, K), bool)
    vG, pulo = np.zeros((T, N + 1), np.int8), np.zeros((T, N + 1), np.int16)
    i, todos = np.arange(N + 1), np.arange(K)
    for t in range(T):
        acum = np.maximum.accumulate(G + PULAR * i)               # pular versos custa por verso
        pulo[t] = np.maximum.accumulate(np.where(G + PULAR * i >= acum, i, 0))
        Gp = acum - PULAR * i
        op = np.full((4, K), -1e9)
        op[0] = L
        op[1, 1:] = V[:-1]
        op[2, 1:] = np.where(repete[1:], -1e9, L[:-1])
        op[3, ini] = Gp[:-1]
        if janelas is not None:
            op[1:, ini[(t < janelas[:, 0]) | (t > janelas[:, 1])]] = -1e9
        vL[t] = op.argmax(axis=0)
        nL = op[vL[t], todos] + e[t, fichas]
        vV[t] = V >= L
        nV = np.maximum(V, L) + e[t, 0]
        nG = Gp + solto[t]
        do_fim = np.maximum(L[fim], V[fim]) + solto[t]
        troca = do_fim > nG[1:]
        vG[t, 1:] = np.where(troca, np.where(L[fim] >= V[fim], 1, 2), 0)
        nG[1:] = np.where(troca, do_fim, nG[1:])
        L, V, G = nL, nV, nG
    _, tipo, k = max((G[-1], "G", N), (L[-1], "L", K - 1), (V[-1], "V", K - 1))
    est = np.full(T, -1, np.int32)
    for t in range(T - 1, -1, -1):
        if tipo == "L":
            est[t] = k
            m = vL[t, k]
            if m == 1:
                tipo, k = "V", k - 1
            elif m == 2:
                k -= 1
            elif m == 3:
                tipo, k = "G", int(pulo[t, linha_de[k]])
        elif tipo == "V":
            tipo = "V" if vV[t, k] else "L"
        elif vG[t, k] == 0:
            k = int(pulo[t, k])
        else:
            tipo, k = "L" if vG[t, k] == 1 else "V", int(fim[k - 1])
    return est


def alinhar(e, alfabeto, versos, janelas=None, pular=PULAR):
    """versos: lista de textos. janelas: por verso, (segundo minimo, maximo) para comecar, ou None.

    Devolve por verso None (nao cantado) ou dict(certeza, palavras=[[palavra, inicio, fim, [[letra, inicio, fim]...]]]).
    """
    fichas, linha_de, dono, usados = [], [], [], []
    for n, texto in enumerate(versos):
        tem = False
        for p, palavra in enumerate(texto.split()):
            for c, letra in enumerate(palavra):
                k = alfabeto.indice.get(base(letra)) if letra.isalpha() else None
                if k:
                    fichas.append(k)
                    linha_de.append(len(usados))
                    dono.append((n, p, c))
                    tem = True
        if tem:
            usados.append(n)
    saida = [None] * len(versos)
    if not fichas:
        return saida
    if janelas is not None:
        janelas = np.array([(0, len(e)) if janelas[n] is None else np.array(janelas[n]) / PASSO for n in usados])
    fichas, linha_de = np.array(fichas), np.array(linha_de)
    est = _caminho(e.astype(np.float64), fichas, linha_de, len(usados), janelas, pular)
    onde = {}
    for t, k in enumerate(est):
        if k >= 0:
            onde.setdefault(int(k), [t, t])[1] = t
    topo = e.max(axis=1)
    porletra = {dono[k]: v for k, v in onde.items()}
    certeza = {dono[k]: float(np.mean(e[a:b + 1, fichas[k]] - topo[a:b + 1])) for k, (a, b) in onde.items()}
    for n in usados:
        palavras, notas = [], []
        for p, palavra in enumerate(versos[n].split()):
            ls = [[palavra[c], *porletra[n, p, c]] for c in range(len(palavra)) if (n, p, c) in porletra]
            notas += [certeza[n, p, c] for c in range(len(palavra)) if (n, p, c) in porletra]
            palavras.append([palavra, ls[0][1] * PASSO, (ls[-1][2] + 1) * PASSO,
                             [[x, a * PASSO, (b + 1) * PASSO] for x, a, b in ls]] if ls else [palavra, None, None, []])
        if notas:
            saida[n] = dict(certeza=float(np.mean(np.exp(notas))), palavras=palavras)
    return saida


def ouvir_letras(e, alfabeto):
    """O que o modelo ouviu, letra a letra: [(letra, quadro)]. Serve so para conferir, nunca para mostrar."""
    g = e.argmax(axis=1)
    return [(alfabeto.letras[k - 1], t) for t, k in enumerate(g) if k and (t == 0 or g[t - 1] != k)]


def encaixar(e, alfabeto, linhas, tempos=None, voz=None):
    """Letra inteira na voz. tempos: inicio de cada verso segundo a internet, se houver. voz: onde ha canto, por quadro.

    Devolve [dict(texto, certeza, palavras)] na ordem em que foi cantado, com refroes extras incluidos.
    Verso que existe na letra e tem voz no lugar dele nunca some: se nao deu para ouvir as letras (grito, coral,
    vogal muito esticada), entra na hora marcada, com as silabas repartidas pela voz.
    """
    voz = np.ones(len(e), bool) if voz is None else np.asarray(voz, bool)[:len(e)]
    r = alinhar(e, alfabeto, linhas)
    confiavel, hora = False, None
    if tempos is not None:
        tempos = np.asarray(tempos, float)
        for _ in range(2):        # a segunda volta usa os versos que a primeira achou
            d = np.array([x["palavras"][0][1] - t if x and x["certeza"] > 0.75 and x["palavras"][0][1] is not None else np.nan
                          for x, t in zip(r, tempos)])
            desvios = _desvios(d)
            if desvios is None:
                break
            # a letra da internet e desta gravacao (inteira ou cortada): cada verso so pode comecar perto da hora marcada
            confiavel, hora = True, tempos[:, None] + desvios
            r = alinhar(e, alfabeto, linhas, [(h.min() - 1.6, h.max() + 1.6) for h in hora], PULAR * 3)
    corte = 0.4 if confiavel else 0.45
    r = [dict(texto=x, **v) if v and v["certeza"] > corte else None for x, v in zip(linhas, r)]
    if not confiavel:
        extras = _repeticoes(e, alfabeto, linhas, [v for v in r if v])
    n = 0
    while n < len(linhas):
        if r[n]:
            n += 1
            continue
        m = n
        while m < len(linhas) and not r[m]:
            m += 1
        # versos n..m-1 ficaram de fora: cabem entre o fim do anterior e o comeco do seguinte
        a = _fim(r[n - 1]) if n else 0.0
        b = _inicio(r[m]) if m < len(linhas) else len(e) * PASSO
        if confiavel:
            marcas = _marcar(hora[n:m], a, b, voz)
            for k in range(n, m):
                if marcas[k - n] is not None:        # None: esse verso ficou na parte cortada da musica
                    ate = next((x for x in marcas[k - n + 1:] if x is not None), b)
                    r[k] = _repartir(linhas[k], voz, marcas[k - n], max(marcas[k - n], min(ate, b)))
        elif 0 < n and m < len(linhas):
            livre = voz[int(a / PASSO):int(b / PASSO)].copy()
            for v in extras:
                livre[max(0, int((_inicio(v) - a) / PASSO)):max(0, int((_fim(v) - a) / PASSO))] = False
            letras = [sum(c.isalpha() for c in x) for x in linhas[n:m]]
            # so entra se houver voz suficiente sem letra (uns 50 ms por letra) e nao voz demais
            if 0.05 < livre.sum() * PASSO / max(1, sum(letras)) < 0.6:
                acum = np.cumsum(livre)
                cortes = [a + PASSO * int(np.searchsorted(acum, acum[-1] * f)) for f in np.cumsum([0] + letras) / sum(letras)]
                for k in range(n, m):
                    r[k] = _repartir(linhas[k], voz, cortes[k - n], cortes[k - n + 1])
        n = m
    versos = [v for v in r if v] + ([] if confiavel else extras)
    return sorted(versos, key=_inicio), confiavel


def _desvios(d):
    """Atraso de cada verso contra a hora da internet. d: atraso dos versos bem ouvidos (NaN nos outros).

    O video pode ser a mesma gravacao com pedacos cortados: o atraso fica parado num valor e pula para outro no corte.
    Devolve (versos, 2): o atraso do trecho anterior e o do seguinte (iguais, longe de um corte). None se nao bate.
    """
    k = np.where(~np.isnan(d))[0]
    if len(k) < 4:
        return None
    opcoes = np.unique(np.round(d[k] / 0.2) * 0.2)
    erro = np.minimum(np.abs(d[k][:, None] - opcoes), 3.0)
    custo, de = erro[0].copy(), np.zeros(erro.shape, int)
    for i in range(1, len(k)):
        m = int(custo.argmin())
        pula = custo[m] + 7.0 < custo            # trocar de atraso so vale com uns tres versos de acordo
        de[i] = np.where(pula, m, np.arange(len(opcoes)))
        custo = np.where(pula, custo[m] + 7.0, custo) + erro[i]
    j, quais = int(custo.argmin()), []
    for i in range(len(k) - 1, -1, -1):
        quais.append(j)
        j = de[i][j]
    quais = np.array(quais[::-1])
    certo = np.abs(d[k] - opcoes[quais])
    if np.median(certo) > 0.6 or np.mean(certo < 1.5) < 0.7:
        return None
    o = np.array([np.median(d[k][(quais == q) & (certo < 1.5)]) if ((quais == q) & (certo < 1.5)).any() else opcoes[q] for q in quais])
    n = np.arange(len(d))
    antes = np.clip(np.searchsorted(k, n, "right") - 1, 0, len(k) - 1)
    depois = np.clip(np.searchsorted(k, n, "left"), 0, len(k) - 1)
    return np.stack([o[antes], o[depois]], axis=1)


def no_trecho(e, alfabeto, linha, a, b):
    """Encaixa um verso num pedaco da musica (segundos). None se nao bate com o que se ouve ali."""
    i, j = max(0, int(a / PASSO)), min(len(e), int(b / PASSO))
    v = alinhar(e[i:j], alfabeto, [linha], None, 2.0)[0] if j - i > 10 else None
    if not v or v["certeza"] < 0.6:
        return None
    for p in v["palavras"]:
        if p[1] is not None:
            p[1], p[2] = p[1] + i * PASSO, p[2] + i * PASSO
            p[3] = [[c, x + i * PASSO, y + i * PASSO] for c, x, y in p[3]]
    return dict(texto=linha, **v)


def _marcar(hora, a, b, voz):
    """Hora de cada verso que nao foi ouvido, entre a e b. No meio deles pode haver um corte: antes dele vale um atraso,
    depois dele vale o outro, e o que nao couber em nenhum lado foi cortado (None)."""
    antes, depois = hora[:, 0], hora[:, 1]
    if np.abs(antes - depois).max() < 0.5:
        return [max(a, x) if x < b else None for x in antes]
    melhor = None
    for x in np.arange(a, b + 0.5, 0.5):
        marca = [h if a - 1 <= h < x - 0.5 else g if x <= g < b else None for h, g in zip(antes, depois)]
        postos = [m for m in marca if m is not None]
        # bom corte: cabe mais verso, e cada um comeca onde ha voz
        nota = sum(0.3 + 0.7 * float(voz[int(max(0, m) / PASSO):int((max(0, m) + 1.5) / PASSO)].mean() if m < len(voz) * PASSO - 2 else 0)
                   for m in postos) - 2 * sum(q <= p for p, q in zip(postos, postos[1:]))
        if melhor is None or nota > melhor[0]:
            melhor = nota, marca
    return [None if m is None else max(a, m) for m in melhor[1]]


def _inicio(v):
    return next(p[1] for p in v["palavras"] if p[1] is not None)


def _fim(v):
    return next(p[2] for p in reversed(v["palavras"]) if p[2] is not None)


def _repartir(texto, voz, a, b):
    """Reparte as silabas do verso pela voz que existe entre a e b (segundos). None se ali nao ha voz."""
    i, j = int(a / PASSO), int(b / PASSO)
    canta = i + np.where(voz[i:j])[0]
    if len(canta) < 25:
        return None
    palavras = texto.split()
    corte = [(silabas(p) + [len(p)]) if any(c.isalpha() for c in p) else [0, len(p)] for p in palavras]
    total = sum(len(c) - 1 for c in corte)
    # ritmo normal de canto; se sobrar voz, quem estica e a ultima silaba
    passo = min(len(canta) / total, 0.45 / PASSO)
    saida, k = [], 0
    for p, c in zip(palavras, corte):
        letras = []
        for x, y in zip(c, c[1:]):
            de = canta[min(len(canta) - 1, int(k * passo))] * PASSO
            k += 1
            ate = (canta[min(len(canta) - 1, int(k * passo))] if k < total else canta[-1] + 1) * PASSO
            ate = max(ate, de + PASSO)
            certas = [q for q in p[x:y] if q.isalpha()] or [p[x]]
            for n, q in enumerate(certas):
                letras.append([q, de + (ate - de) * n / len(certas), de + (ate - de) * (n + 1) / len(certas)])
        saida.append([p, letras[0][1], letras[-1][2], letras])
    return dict(texto=texto, certeza=0.0, palavras=saida)


def _repeticoes(e, alfabeto, linhas, versos):
    """Trecho com voz que ficou sem letra: tenta os versos conhecidos (refrao cantado mais vezes que o escrito)."""
    ocupado = np.zeros(len(e), bool)
    for v in versos:
        q = [p for p in v["palavras"] if p[1] is not None]
        ocupado[int(q[0][1] / PASSO):int(q[-1][2] / PASSO) + 1] = True
    livres = [t for _, t in ouvir_letras(e, alfabeto) if not ocupado[t]]
    grupos, extra = [], []
    for t in livres:
        if grupos and t - grupos[-1][-1] < 150 and not ocupado[grupos[-1][-1]:t].any():
            grupos[-1].append(t)
        else:
            grupos.append([t])
    for g in grupos:
        if len(g) < 10:
            continue
        a, b = max(0, g[0] - 10), min(len(e), g[-1] + 25)
        for x, v in zip(linhas, alinhar(e[a:b], alfabeto, linhas, None, 2.0)):
            if v and v["certeza"] > 0.8 and sum(len(p[3]) for p in v["palavras"]) >= 8:
                for p in v["palavras"]:
                    if p[1] is not None:
                        p[1], p[2] = p[1] + a * PASSO, p[2] + a * PASSO
                        p[3] = [[c, i + a * PASSO, f + a * PASSO] for c, i, f in p[3]]
                extra.append(dict(texto=x, **v))
    return extra


VOGAIS = "aeiouy"
JUNTAS = {"ch", "lh", "nh", "qu", "gu", "ph", "th", "sh"} | {a + b for a in "pbtdcgfv" for b in "rl"}
DITONGOS = {a + b for a in "aeo" for b in "iu"} | {"ui", "iu", "ao", "oe", "ae"}


def silabas(palavra):
    """Posicao em que cada silaba comeca (portugues; aproximado para outras linguas)."""
    p = [base(c) if c.isalpha() else "-" for c in palavra]
    nucleos, i = [], 0
    while i < len(p):
        if p[i] in VOGAIS and not (p[i] == "u" and i and p[i - 1] in "qg" and i + 1 < len(p) and p[i + 1] in VOGAIS):
            par = "".join(p[i:i + 2])
            til = palavra[i] in "ãõÃÕ"
            junto = par in DITONGOS and (til or par not in ("ao", "oe", "ae")) and palavra[i + 1:i + 2] not in ("í", "ú")
            nucleos.append((i, i + (1 if junto else 0)))
            i += 2 if junto else 1
        else:
            i += 1
    inicios = [0]
    for (_, f), (a, _) in zip(nucleos, nucleos[1:]):
        meio = a - f - 1
        if meio <= 1:
            inicios.append(f + 1)
        else:
            inicios.append(a - 2 if "".join(p[a - 2:a]) in JUNTAS else a - 1)
    return inicios
