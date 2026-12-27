"""Entrada e saida de som: modos rapidos do Windows, e medida do delay."""
import gc
import sys
import re
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

BLOCO_MINIMO = 128


class ErroDeSom(Exception):
    """Problema de som com texto pronto para mostrar na tela."""


def _iniciar_com():
    """O Windows exige isto em cada thread que abre aparelhos de som."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.ole32.CoInitializeEx(None, 2)


# Toda conversa com a placa de som passa por esta unica thread.
FIO = ThreadPoolExecutor(1, "som", _iniciar_com)


def recarregar(sd):
    """Faz o PortAudio enxergar aparelhos ligados depois que o programa abriu."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        pass  # segue com a lista antiga


def adaptar(mono, canais):
    return np.repeat(mono[:, None], canais, axis=1)


def calcular_delay(gravado, clique, inicios, taxa, max_ms=500):
    """Delay em ms de cada clique, por correlacao. Ignora os que nao aparecem."""
    achados = []
    for ini in inicios:
        trecho = gravado[ini:ini + int(taxa * max_ms / 1000) + len(clique)]
        if len(trecho) < len(clique):
            continue
        c = np.abs(np.correlate(trecho - trecho.mean(), clique, "valid"))
        pico = int(c.argmax())
        if c[pico] > 8 * (np.median(c) + 1e-9) and c[pico] > 1e-3:
            achados.append(pico * 1000 / taxa)
    return achados


def achar_api(sd, nome):
    return next((a for a in sd.query_hostapis() if nome in a["name"]), None)


def prioridade_alta():
    """Pede ao Windows para nao interromper o audio."""
    gc.collect()
    gc.freeze()
    sys.setswitchinterval(0.0005)
    try:
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)      # sem isso o Windows arredonda as esperas para 15 ms
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x80)
    except (ImportError, AttributeError, OSError):
        pass


def modos(sd, entrada, saida):
    """Lista os modos a tentar, do mais rapido para o mais lento."""
    lista = []
    asio = achar_api(sd, "ASIO")
    if asio:
        for d in asio["devices"]:
            info = sd.query_devices(d)
            if info["max_input_channels"] and info["max_output_channels"]:
                taxa = int(info["default_samplerate"])
                lista += [dict(modo="ASIO", entrada=d, saida=d, taxa=taxa, bloco=b,
                               nome_entrada=info["name"], nome_saida=info["name"]) for b in (32, 64, 128, 256)]
    ne, ns = sd.query_devices(entrada)["name"], sd.query_devices(saida)["name"]
    padrao = int(sd.query_devices(saida)["default_samplerate"])
    base = dict(entrada=entrada, saida=saida, nome_entrada=ne, nome_saida=ns)
    for taxa in dict.fromkeys([48000, padrao, 44100]):
        lista += [dict(base, modo="WASAPI exclusivo", taxa=taxa, bloco=b) for b in (48, 64, 96, 128, 144, 192, 256, 480)]
    lista += [dict(base, modo="WASAPI compartilhado", taxa=padrao, bloco=b) for b in (128, 480)]
    return lista


def abrir_modo(sd, m, fabrica):
    """Abre um modo; devolve (stream, estado) ou levanta o erro do driver."""
    di, do = sd.query_devices(m["entrada"]), sd.query_devices(m["saida"])
    co = min(2, do["max_output_channels"])
    exclusivo = m["modo"] == "WASAPI exclusivo"
    extra = None
    if m["modo"].startswith("WASAPI"):
        # no modo compartilhado o Windows converte, se microfone e saida tiverem taxas diferentes
        extra = sd.WasapiSettings(exclusive=True) if exclusivo else sd.WasapiSettings(auto_convert=True)
    erro = None
    # saida em float: a placa recebe 24 bits quando aceita, e som baixo nao chia
    tentativas = [(ci, saida) for ci in dict.fromkeys([min(2, di["max_input_channels"]), 1])
                  for saida in (("float32", "int16") if exclusivo else ("float32",))]
    for ci, saida in tentativas:
        cb, estado = fabrica(m["taxa"], co)
        s = None
        try:
            s = sd.Stream(device=(m["entrada"], m["saida"]), samplerate=m["taxa"], blocksize=m["bloco"],
                          channels=(ci, co), dtype=("int16" if exclusivo else "float32", saida), latency="low",
                          extra_settings=(extra, extra) if extra else None, callback=cb)
            s.start()
            return s, estado
        except Exception as e:
            erro = e
            if s is not None:
                s.close()
    raise erro


def medir_modo(sd, m, segundos=4, alto=1.0):
    """Mede o delay real de um modo. Devolve (ms ou None, falhas, volume captado, cliques ouvidos)."""
    s, est = abrir_modo(sd, m, fabrica_medir(segundos, alto))
    try:
        limite = time.time() + segundos + 3
        while est["pos"] < est["total"] and time.time() < limite:
            time.sleep(0.05)
    finally:
        s.stop()
        s.close()
    r = calcular_delay(est["grav"], est["clique"], est["inicios"], m["taxa"])
    # exige cliques repetidos e coerentes; um eco solto nao conta
    if len(r) < 3 or np.percentile(r, 75) - np.percentile(r, 25) > 3:
        return None, est["falhas"], float(np.abs(est["grav"]).max()), len(r)
    return float(np.median(r)), est["falhas"], float(np.abs(est["grav"]).max()), len(r)


# O microfone que vem dentro do notebook pega a sala toda e a propria caixa: ninguem deve cantar nele. So sai da lista
# quando o nome nao deixa duvida. "Microfone (Realtek)" sozinho pode ser um de fio na entrada do PC, e esse fica
CONJUNTO = re.compile(r"^\W*(microphone array|mic array|(grupo|conjunto|matriz|array|agrupaci\S+) (de )?(microfon|micr[oó]fon))", re.I)
CHIP = re.compile(r"realtek|intel|amd|conexant|synaptics|cirrus|smart sound|high definition audio|senary|\bsst\b|qualcomm|soundwire|dmic", re.I)
DENTRO = re.compile(r"^\W*(internal mic|built-?in mic|microfone (interno|integrado|embutido)|microfones? internos?)", re.I)
FORA = re.compile(r"usb|bluetooth|hands-?free|headset|webcam|camera|c[aâ]mera", re.I)


def embutido(nome):
    """E, com certeza, o microfone de dentro do notebook?"""
    nome = " ".join((nome or "").split())
    return not FORA.search(nome) and bool(DENTRO.search(nome) or CONJUNTO.search(nome) and CHIP.search(nome))


def aparelhos(sd):
    """Microfones e saidas disponiveis, com os padroes do Windows. O microfone de dentro do notebook nao entra."""
    api = achar_api(sd, "WASAPI")
    if not api:
        raise ErroDeSom("Não achei o sistema de som do Windows.")
    todos = [(d, sd.query_devices(d)) for d in api["devices"]]
    todos = [(d, i) for d, i in todos if not (i["max_input_channels"] and embutido(i["name"]))]
    padrao, mics = api["default_input_device"], [d for d, i in todos if i["max_input_channels"]]
    if padrao not in mics:
        padrao = mics[0] if mics else -1
    return dict(
        entradas=[i["name"] for _, i in todos if i["max_input_channels"]],
        saidas=[i["name"] for _, i in todos if i["max_output_channels"]],
        ids_entrada={i["name"]: d for d, i in todos if i["max_input_channels"]},
        ids_saida={i["name"]: d for d, i in todos if i["max_output_channels"]},
        entrada_padrao=padrao, saida_padrao=api["default_output_device"])


def resolver(sd, nome_entrada, nome_saida):
    """Numeros do microfone e da saida escolhidos; sem escolha, os padroes."""
    a = aparelhos(sd)
    def achar(ids, nome, padrao):         # a tela junta espacos repetidos do nome
        return next((d for n, d in ids.items() if nome and nome_igual(n, nome)), padrao)
    ent = achar(a["ids_entrada"], nome_entrada, a["entrada_padrao"])
    sai = achar(a["ids_saida"], nome_saida, a["saida_padrao"])
    if ent is None or ent < 0:
        raise ErroDeSom("Não achei nenhum microfone pra cantar. Conecte um no PC ou entre pelo celular.")
    if sai is None or sai < 0:
        raise ErroDeSom("Não achei nenhuma saída de som.")
    return ent, sai


def escolher(resultados):
    """O menor delay entre os modos sem falhas; se todos falharem, o que falha menos."""
    ok = [x for x in resultados if x["ms"] is not None]
    if not ok:
        return None
    # bloco minusculo mede bem parado, mas estala com a musica e a analise rodando junto
    limpos = [x for x in ok if x["falhas"] <= 1 and x["bloco"] >= BLOCO_MINIMO] or [x for x in ok if x["falhas"] <= 1]
    return min(limpos, key=lambda x: x["ms"]) if limpos else min(ok, key=lambda x: (x["falhas"], x["ms"]))


def para_float(x):
    x = x.astype(np.float32) / (32768 if x.dtype == np.int16 else 1)
    return x.mean(axis=1)


def escrever(out, mono):
    mono = np.clip(mono, -1, 1)
    out[:] = adaptar(mono * 32767 if out.dtype == np.int16 else mono, out.shape[1])


def fabrica_medir(segundos=6, alto=1.0):
    def f(taxa, canais):
        # assobio curto de 900 a 5000 Hz: caixa de monitor toca bem e destaca do ruido da sala
        n = int(0.04 * taxa)
        x = np.arange(n) / taxa
        clique = (np.sin(2 * np.pi * (900 * x + (5000 - 900) / 0.08 * x ** 2)) * np.hanning(n)).astype(np.float32)
        total = segundos * taxa
        inicios = list(range(taxa // 2, total - int(0.6 * taxa), int(0.6 * taxa)))
        tocar = np.zeros(total, np.float32)
        for i in inicios:
            tocar[i:i + n] = clique * 0.6 * alto
        est = dict(pos=0, grav=np.zeros(total, np.float32), clique=clique, inicios=inicios, total=total, falhas=0)

        def cb(ent, sai, q, t, status):
            est["falhas"] += bool(status)
            p = est["pos"]
            k = max(0, min(q, total - p))
            bloco = np.zeros(q, np.float32)
            if k:
                est["grav"][p:p + k] = para_float(ent)[:k]
                bloco[:k] = tocar[p:p + k]
            escrever(sai, bloco)
            est["pos"] = p + q
        return cb, est
    return f


def ajustar(sd, entrada, saida, avisar, registrar=lambda texto: None, fator=lambda modo: 1.0):
    """Mede todos os modos e devolve o melhor. Se nao der, levanta ErroDeSom com o motivo certo."""
    lista, res, visto, erros, pico = modos(sd, entrada, saida), [], set(), [], 0.0
    registrar(f"microfone {sd.query_devices(entrada)['name']} | saida {sd.query_devices(saida)['name']}")
    for i, m in enumerate(lista):
        avisar(i / len(lista), m)
        if any(x[0] == m["modo"] and x[1] != m["taxa"] for x in visto):
            continue
        rotulo = f"{m['modo']} {m['taxa']} Hz bloco {m['bloco']}"
        try:
            ms, falhas, alto, ouvidos = medir_modo(sd, m, alto=max(0.1, fator(m["modo"])))
        except Exception as e:
            erros.append(str(e))
            registrar(f"{rotulo}: recusado, {e}")
            continue
        pico = max(pico, alto)
        registrar(f"{rotulo}: delay {ms}, falhas {falhas}, volume captado {alto:.4f}, cliques {ouvidos}")
        visto.add((m["modo"], m["taxa"]))
        res.append(dict(m, ms=ms, falhas=falhas))
    melhor = escolher(res)
    if melhor:
        return melhor
    if not res:
        raise ErroDeSom("O Windows não deixou usar esse microfone com essa saída. Feche programas que usam o som "
                        f"ou escolha outra saída. ({erros[-1] if erros else 'sem detalhes'})")
    if pico < 0.002:
        raise ErroDeSom("O microfone está mudo. Veja o botão de mudo dele e, no Windows, a permissão de microfone.")
    raise ErroDeSom("O microfone funciona, mas não ouvi os toques. Eles saíram na saída escolhida? "
                    "Aumente o volume e encoste o microfone na caixa.")


def mesmo_aparelho(sd, m, entrada, saida):
    """O modo guardado ainda vale para este microfone e esta saida?"""
    try:
        if m["modo"] == "ASIO":
            return sd.query_devices(m["entrada"])["name"] == m["nome_entrada"]
        return (m["nome_entrada"] == sd.query_devices(entrada)["name"] and m["nome_saida"] == sd.query_devices(saida)["name"]
                and (m.get("separado") or (m["entrada"], m["saida"]) == (entrada, saida)))
    except Exception:
        return False


def abrir(sd, entrada, saida, fabrica, guardado=None, registrar=lambda texto: None):
    """Abre o modo guardado; sem ele, um modo rapido com folga. Devolve (stream, estado, modo)."""
    tentar = [guardado] if guardado else []
    tentar += [m for m in modos(sd, entrada, saida) if m["bloco"] >= 144 and m["modo"] != "ASIO"]
    tentar += [m for m in modos(sd, entrada, saida) if m["modo"] == "WASAPI compartilhado"]
    erro, motivos = None, []
    for m in tentar:
        try:
            s, est = abrir_modo(sd, m, fabrica)
            return s, est, m
        except Exception as e:
            erro = e
            motivos.append(f"{m['modo']} {m['taxa']}/{m['bloco']}: {e}")
    registrar(" | ".join(motivos))
    raise ErroDeSom("Não consegui abrir o som. Feche outros programas que usam o microfone e tente de novo. "
                    f"({erro})")


# Folga da saida: mais folga aguenta mais soluco do Windows, com um pouco mais de delay
FOLGAS = (dict(bloco=256), dict(bloco=480), dict(bloco=480, compartilhado=True),
          dict(bloco=960, compartilhado=True))        # a ultima so no automatico, para PC que nao da conta das outras: metade da conta


class Junta:
    """Liga o microfone a caixa sem amarrar um no outro.

    Microfone e caixa sao aparelhos com relogios diferentes. Amarrados, um soluco do microfone vira buraco na musica.
    Aqui cada um anda no seu ritmo: o microfone enche esta fila e a caixa tira dela, esticando ou encolhendo a voz
    menos de 0,3% para a fila nunca secar nem crescer. A musica nao passa por aqui.
    """
    TAM = 1 << 15

    def __init__(self, taxa_mic, taxa_caixa, margem=None, rede=False):
        """rede: o som vem de um celular, e o Wi-Fi entrega aos trancos: precisa de mais folga, que diminui se ficar calmo."""
        self.taxa = taxa_mic
        self.razao = taxa_mic / taxa_caixa          # ha microfone (camera, por exemplo) que so grava em 16 ou 32 kHz
        self.fila = np.zeros(self.TAM, np.float32)
        self.entrou = 0                     # so o microfone escreve
        self.leu = None                     # so a caixa escreve; posicao quebrada
        self.rede, self.teto, self.cresce = rede, *((0.045, 0.0015) if rede else (0.015, 0.001))
        self.precisou = []                  # rede: quanta reserva cada pedaco de 0,4 s gastou, nos ultimos 12 s
        self.margem = self.taxa * min(self.teto, margem or (0.006 if rede else 0.0015))      # o que ja se aprendeu deste microfone
        self.calma = 0
        self.excesso, self.pulos, self.menores = 0.0, 0, []
        self.sobras, self.passo = [], 1.0
        self.secou = 0
        self.caixa, self.lugar, self.guia, self.inventado, self.andou = None, None, None, False, 0      # ver eco.py
        self.volta, self.k, self.fim = None, 0, 0      # rede: a falha que esta sendo disfarcada agora

    def guardar(self, m):
        i = self.entrou % self.TAM
        k = min(len(m), self.TAM - i)
        self.fila[i:i + k] = m[:k]
        self.fila[:len(m) - k] = m[k:]
        self.entrou += len(m)

    def tirar(self, q):
        """O proximo bloco do microfone, ja no ritmo da caixa. Em guia fica o que a caixa tocava, no mesmo ritmo dele."""
        self.inventado = self.volta is not None
        if self.caixa is not None and self.lugar is None and self.leu is not None:
            self.lugar = self.caixa.tocou - self.leu / self.razao - 2 * q
        y = self._tirar(q)
        if self.lugar is None or y.ndim == 1:
            self.guia = None
            return y if y.ndim == 1 else y[0]
        self.guia = y[1:]
        # a referencia so pode usar o que ja tocou. Os relogios andam diferente: de vez em quando ela muda um bloco inteiro
        falta = self.lugar + self.leu / self.razao - self.caixa.tocou
        self.andou = 0
        if falta > -2:
            self.lugar -= q
            self.andou = -1
        elif falta < -2 * q - 0.02 * self.taxa / self.razao:
            self.lugar += q
            self.andou = 1
        return y[0]

    def _tirar(self, q):
        entrou, anda = self.entrou, q * self.razao
        if self.leu is None:
            if entrou < anda + self.margem + 4:
                return np.zeros(q, np.float32)
            self.leu = entrou - anda - self.margem
        if self.volta is not None:
            return self._cobrir(q)
        passo = self.razao * self.passo
        fim = self.leu + q * passo
        sobra = entrou - fim - 3
        if sobra < 0 and self.rede:
            return self._comecar_a_cobrir(q, passo)
        if sobra < 0 or sobra > (self.margem + self.taxa * 0.04 if self.rede else self.taxa * 0.08):      # secou, ou acumulou por um soluco grande: recomeca suave
            self.secou += sobra < 0
            if sobra < 0:
                self.margem, self.calma = min(self.margem + self.taxa * self.cresce, self.taxa * self.teto), 0
            return self._pular(entrou - anda - self.margem - 3, self.leu, q, entrou - 3)
        y = self._ler(self.leu, q, passo)
        self.leu = fim
        self.sobras.append(sobra)
        if len(self.sobras) * anda > self.taxa * 0.4:
            self.calma += 1
            if self.rede:
                self._reservar(self.margem - min(self.sobras))
            erro = self.excesso = (min(self.sobras) - self.margem) / self.taxa
            self.menores = self.menores[-3:] + [erro]
            # voz parada na fila ha mais de um segundo e delay a toa: esvazia de uma vez, em vez de levar meio minuto
            ult = self.menores[-2:] if self.rede else self.menores
            if len(ult) == (2 if self.rede else 4) and min(ult) > (0.004 if self.rede else 0.006):
                self.pulos += 1
                de = fim - q * passo
                return self._pular(de + min(ult) * self.taxa, de, q)
            self.passo = 1 + float(np.clip(erro * 0.8, -0.003, 0.003))
            self.sobras = []
        return y

    def _reservar(self, gastou):
        """A reserva segue o que este Wi-Fi anda pedindo: cresce na hora em que ele piora e volta a encolher quando acalma.
        O pior solto dos ultimos 12 s nao conta: um soluco so se disfarca, e nao vale delay para a musica inteira."""
        self.precisou = self.precisou[-29:] + [gastou]
        pior = sorted(self.precisou)[-2:][0] if len(self.precisou) > 1 else 0.0
        alvo = min(self.taxa * self.teto, max(self.taxa * 0.004, pior + self.taxa * 0.002))
        self.margem = alvo if alvo > self.margem else max(alvo, self.margem - self.taxa * 0.0005)

    # --- o Wi-Fi solucou: em vez de guardar muito som de reserva (que vira delay), repete a ultima onda da voz por um instante
    def _comecar_a_cobrir(self, q, passo):
        fim = self.entrou - 3
        n = max(0, min(q - 1, int((fim - self.leu) / passo)))
        tudo = self._ler(self.leu, q, passo, fim)
        real = tudo[..., :n]
        self.secou += 1
        self.falta0 = self.margem
        x = self.fila[(np.arange(int(fim) - int(0.036 * self.taxa), int(fim))) % self.TAM]
        j, menor = int(0.012 * self.taxa), int(0.0022 * self.taxa)
        molde, dela = x[-j:], x[:-1]
        c = np.correlate(dela, molde, "valid")[::-1]            # c[k]: parecido com ele mesmo k+1 amostras atras
        e = np.sqrt(np.convolve(dela ** 2, np.ones(j), "valid")[::-1] + 1e-9)
        k = menor + int((c[menor:] / e[menor:]).argmax()) + 1
        onda = x[-k:].copy()
        s = min(k // 4, 48)                                     # emenda a ponta com o comeco, para repetir sem estalo
        onda[-s:] = onda[-s:] * np.linspace(1, 0, s, dtype=np.float32) + x[-k - s:-k] * np.linspace(0, 1, s, dtype=np.float32)
        self.volta, self.k, self.fim = onda, 0, int(fim)
        self.inventado = True
        if tudo.ndim > 1:
            tudo[0, n:] = self._onda(q - n)
            return tudo
        return np.concatenate([real, self._onda(q - n)]).astype(np.float32)

    def _onda(self, n):
        """Mais n amostras da onda repetida, sumindo em 45 ms (no ritmo da caixa: a diferenca nao se nota)."""
        i = self.k + np.arange(n)
        self.k += n
        g = np.clip(1.15 - i / (0.045 * self.taxa / self.razao), 0, 1).astype(np.float32)
        return self.volta[(i * self.razao).astype(int) % len(self.volta)] * g

    def _cobrir(self, q):
        y, anda = self._onda(q), q * self.razao
        if self.entrou - 3 - self.fim < anda + 0.001 * self.taxa:
            return y
        self._reservar(self.falta0 + self.k * self.razao)       # teria bastado isto para nao falhar
        # voltou: entra direto no som mais novo. O que chegou atrasado ja passou da hora
        de = max(self.fim, self.entrou - 3 - anda - self.margem)
        novo = self._ler(de, q, self.razao)
        if novo.ndim > 1:
            y = np.vstack([y[None], novo[1:]])
        self.leu, self.volta, self.sobras, self.menores, self.passo = de + anda, None, [], [], 1.0
        m = min(q, int(0.004 * self.taxa / self.razao))
        r = np.ones(q, np.float32)
        r[:m] = np.linspace(0, 1, m, dtype=np.float32)
        return y * (1 - r) + novo * r

    def _pular(self, para, de, q, ate=None):
        """Troca de lugar na fila, passando de um ponto para o outro sem estalo. ate: onde o som acaba."""
        antigo, novo = self._ler(de, q, self.razao * self.passo, ate), self._ler(para, q, self.razao)
        self.leu, self.sobras, self.menores, self.passo = para + q * self.razao, [], [], 1.0
        r = np.linspace(0, 1, q, dtype=np.float32)
        return antigo * (1 - r) + novo * r

    def _ler(self, de, q, passo, ate=None):
        """Le entre as amostras, com curva de quatro pontos."""
        pos = de + np.arange(q) * passo
        if ate is not None:
            pos = np.minimum(pos, ate)
        i = np.floor(pos).astype(np.int64)
        f = (pos - i).astype(np.float32)
        a, b, c, d = (self.fila[(i + k) % self.TAM] for k in (-1, 0, 1, 2))
        y = b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))
        if self.caixa is None or self.lugar is None:
            return y
        return np.vstack([y[None], self.caixa.ler(np.minimum(pos / self.razao + self.lugar, self.caixa.tocou - 3))])


def base_separada(sd, entrada, saida, taxa):
    return dict(entrada=entrada, saida=saida, nome_entrada=sd.query_devices(entrada)["name"],
                nome_saida=sd.query_devices(saida)["name"], taxa=taxa, separado=True)


def ritmos_mic(sd, entrada, taxa):
    """Jeitos de abrir o microfone, do mais rapido para o mais lento."""
    dele = int(sd.query_devices(entrada)["default_samplerate"])
    rapidos = dict.fromkeys([taxa, dele, 44100, 32000, 16000])
    return [dict(exclusivo=True, taxa=t) for t in rapidos] + [
        dict(exclusivo=False, taxa=t) for t in dict.fromkeys([dele, taxa])]


def nome_igual(a, b):
    """A tela junta espacos repetidos do nome do aparelho."""
    return " ".join((a or "").split()) == " ".join((b or "").split())


def celular(sd, d):
    """Este aparelho e um celular? (ver som.py)"""
    f = getattr(sd, "da_rede", None)
    return bool(f and f(d))


def tempo_na_folga(guardado, folga):
    """Delay medido com esta folga; se ela nao foi medida, a conta a partir da normal."""
    return guardado["tempos"].get(str(folga)) or guardado["ms"] + (-10.5, 0, 4, 20)[folga]


def achar_direto(sd, entrada):
    """O mesmo microfone, visto direto pelo driver (WDM-KS). None se nao houver."""
    def apelido(n):
        return " ".join(n[n.find("(") + 1:n.rfind(")")].split()).lower() if "(" in n else " ".join(n.split()).lower()
    api, meu = achar_api(sd, "WDM-KS"), apelido(sd.query_devices(entrada)["name"])
    return next((d for d in (api or {}).get("devices", []) if sd.query_devices(d)["max_input_channels"]
                 and apelido(sd.query_devices(d)["name"]) == meu), None)


def _ws(sd, exclusivo):
    return sd.WasapiSettings(exclusive=True) if exclusivo else sd.WasapiSettings(auto_convert=True)


def _ligar(classe, **opcoes):
    x = classe(latency="low", **opcoes)
    try:
        x.start()
    except Exception:
        x.close()
        raise
    return x


def abrir_mic(sd, entrada, ritmos, taxa):
    """Liga um microfone no primeiro ritmo que ele aceitar. Devolve (stream, fila, ritmo)."""
    erro = None
    for ritmo in ritmos:
        quem = achar_direto(sd, entrada) if ritmo.get("direto") else entrada
        rede = celular(sd, entrada)
        if quem is None:
            continue
        for canais in dict.fromkeys([min(2, sd.query_devices(quem)["max_input_channels"]), 1]):
            junta = Junta(ritmo["taxa"], taxa, ritmo.get("margem"), rede)

            def ouvir(ent, q, t, status, junta=junta):
                junta.guardar(para_float(ent))
            try:
                return _ligar(sd.InputStream, device=quem, samplerate=ritmo["taxa"], channels=canais, callback=ouvir,
                              blocksize=ritmo.get("bloco", max(32, 128 * ritmo["taxa"] // 48000)) if ritmo["exclusivo"] else 0,
                              dtype="int16" if ritmo["exclusivo"] else "float32",
                              extra_settings=None if ritmo.get("direto") else _ws(sd, ritmo["exclusivo"])), junta, ritmo
            except Exception as e:
                erro = e
    raise erro or ErroDeSom("Esse microfone não abriu.")


def abrir_separado(sd, base, folga, ritmos, fabrica, usar_junta):
    """Abre a caixa e o microfone cada um por si. Devolve (streams, modo usado)."""
    f, do = FOLGAS[folga], sd.query_devices(base["saida"])
    exclusiva, taxa = not f.get("compartilhado"), base["taxa"]
    canais = min(2, do["max_output_channels"])
    cb, _ = fabrica(taxa, canais)
    mic, junta, ritmo = abrir_mic(sd, base["entrada"], ritmos, taxa)
    usar_junta(junta)
    erro = None
    for tipo in ("float32", "int16") if exclusiva else ("float32",):
        try:
            s = _ligar(sd.OutputStream, device=base["saida"], samplerate=taxa, blocksize=f["bloco"], dtype=tipo,
                       channels=canais, callback=cb, extra_settings=_ws(sd, exclusiva))
            return [mic, s], dict(base, bloco=f["bloco"], folga=folga, ritmo=ritmo,
                                  modo="WASAPI exclusivo" if exclusiva else "WASAPI compartilhado")
        except Exception as e:
            erro = e
    mic.close()
    raise erro


LENTO = 90          # ms: a partir daqui, a voz na caixa ja incomoda quem canta


def medir_separado(sd, base, folga, ritmos, alto, segundos=7):
    """Toca cliques e ouve a volta pelo mesmo caminho usado para cantar. Devolve (ms ou None, volume, modo, como foi)."""
    guarda = {}

    def fabrica(taxa, canais):
        juntos, est = fabrica_medir(segundos, alto)(taxa, canais)
        guarda["est"] = est

        def cb(sai, q, t, status):
            j = guarda.get("junta")
            juntos((j.tirar(q) if j else np.zeros(q, np.float32))[:, None], sai, q, t, status)
        return cb, est
    ss, modo = abrir_separado(sd, base, folga, ritmos, fabrica, lambda j: guarda.__setitem__("junta", j))
    est = guarda["est"]
    try:
        limite = time.time() + segundos + 3
        while est["pos"] < est["total"] and time.time() < limite:
            time.sleep(0.05)
    finally:
        for x in ss:
            x.abort()
            x.close()
    # os primeiros cliques pegam o microfone ainda se acertando com a caixa: so valem os de depois
    r = calcular_delay(est["grav"], est["clique"], est["inicios"][5:], base["taxa"])
    volume, j = float(np.abs(est["grav"]).max()), guarda["junta"]
    como = dict(cliques=[round(x) for x in r], fila=round((j.margem / j.taxa + j.excesso) * 1000, 1), secou=j.secou,
                pulos=j.pulos, aparelho=[round(float(x.latency) * 1000, 1) for x in ss], margem=round(j.margem / j.taxa, 4))
    if len(r) < 3 or np.percentile(r, 75) - np.percentile(r, 25) > 8:
        return None, volume, modo, como
    return float(np.median(r)), volume, modo, como


def ajustar_separado(sd, entrada, saida, avisar, registrar, fator, sondar=None):
    """Acha o jeito mais rapido de abrir este microfone e mede o delay de cada folga."""
    registrar(f"microfone {sd.query_devices(entrada)['name']} | saida {sd.query_devices(saida)['name']}")
    alto, pico, erros, bons = max(0.1, fator("WASAPI exclusivo")), 0.0, [], []
    base = base_separada(sd, entrada, saida, 48000)
    ritmos = ritmos_mic(sd, entrada, 48000)
    passos = len(ritmos) + 2
    margens = []

    def medir(folga, ritmo, k):
        nonlocal pico
        avisar(k / passos, None)
        rotulo = f"folga {folga}, microfone {'rapido' if ritmo['exclusivo'] else 'normal'} {ritmo['taxa']} Hz"
        if "bloco" in ritmo:
            rotulo += f" bloco {ritmo['bloco']}"
        try:
            ms, volume, modo, como = medir_separado(sd, base, folga, [ritmo], alto)
        except Exception as e:
            erros.append(str(e))
            registrar(f"{rotulo}: recusado, {e}")
            return None
        pico = max(pico, volume)
        registrar(f"{rotulo}: delay {ms if ms is None else round(ms, 1)}, volume captado {volume:.3f}, {como}")
        if ms is not None:
            margens.append(como["margem"])
        return ms
    for k, ritmo in enumerate(ritmos):
        if any(x["exclusivo"] for _, x in bons):
            continue              # um ritmo rapido ja serviu, e o normal e sempre mais lento
        ms = medir(1, ritmo, k)
        if ms is not None:
            bons.append((ms, ritmo))
    if not bons:
        if pico and pico < 0.002:
            raise ErroDeSom("O microfone está mudo. Veja o botão de mudo dele e, no Windows, a permissão de microfone.")
        if pico:
            raise ErroDeSom("O microfone funciona, mas não ouvi os toques. Eles saíram na saída escolhida? "
                            "Aumente o volume e encoste o microfone na caixa.")
        raise ErroDeSom("O Windows não deixou usar esse microfone com essa saída. Feche programas que usam o som "
                        f"ou escolha outra saída. ({erros[-1] if erros else 'sem detalhes'})")
    ms, ritmo = min(bons, key=lambda x: x[0])
    rede = celular(sd, entrada)
    if ms > LENTO and ritmo["exclusivo"] and not rede:         # microfone de camera costuma atrasar: tenta outros jeitos de pedir o som
        jeitos = [dict(ritmo, bloco=b) for b in (0, ritmo["taxa"] // 200, ritmo["taxa"] // 100)]
        passos += len(jeitos)
        for k, x in enumerate(jeitos):
            novo = medir(1, x, len(ritmos) + k)
            if novo is not None and novo < ms - 3:
                ms, ritmo = novo, x
    if ms > LENTO and sondar and not rede:
        r = sondar(alto)
        registrar(f"direto no driver: {r}")
        if r.get("ms") and r["ms"] < ms - 8:
            ms, ritmo, margens = r["ms"], r["ritmo"], [r["como"]["margem"]]
    ritmo = dict(ritmo, margem=float(np.median(margens)))
    tempos = {"1": ms}
    if ritmo.get("direto"):             # neste modo, medir de novo aqui poderia derrubar o app: vale a conta
        return dict(base, modo="WASAPI exclusivo", bloco=FOLGAS[1]["bloco"], ritmo=ritmo, ms=ms, tempos=tempos, falhas=0)
    for k, folga in enumerate((0, 2)):
        x = medir(folga, ritmo, passos - 2 + k)
        if x is not None:
            tempos[str(folga)] = x
    return dict(base, modo="WASAPI exclusivo", bloco=FOLGAS[1]["bloco"], ritmo=ritmo, ms=ms, tempos=tempos, falhas=0)


class Escuta:
    """Liga varios microfones so para ver quem esta falando em qual. Nada e gravado nem tocado."""

    def __init__(self, sd, nomes, ganhos):
        recarregar(sd)
        ids = aparelhos(sd)["ids_entrada"]
        self.streams, self.picos, self.ganhos = [], [0.0] * len(nomes), ganhos
        self.fundo, self.topo = [0.004] * len(nomes), 0.0
        for k, nome in enumerate(nomes):
            ent = next((i for n, i in ids.items() if nome_igual(n, nome)), None)
            if ent is None:
                continue

            def ouvir(x, q, t, status, k=k):
                x = para_float(x)
                self.picos[k] = max(self.picos[k], float(np.sqrt((x ** 2).mean())))
            try:
                info = sd.query_devices(ent)
                s = sd.InputStream(device=ent, samplerate=int(info["default_samplerate"]), channels=min(2, info["max_input_channels"]),
                                   dtype="float32", extra_settings=sd.WasapiSettings(auto_convert=True), callback=ouvir)
                s.start()
                self.streams.append(s)
            except Exception:
                pass                # este nao acende, os outros sim

    def niveis(self):
        """0 a 1 para cada microfone. O som de uma pessoa chega em todos: so acende onde ela esta perto."""
        f = []
        for k, g in enumerate(self.ganhos):
            v, self.picos[k] = self.picos[k] * g, 0.0
            self.fundo[k] = v if v < self.fundo[k] else self.fundo[k] * 1.004 + 1e-6
            f.append(v if v > max(0.006, 3.5 * self.fundo[k]) else 0.0)
        self.topo = max(max(f, default=0), self.topo * 0.85)      # lembra por uns instantes: o eco chega depois
        return [round(min(1.0, (v / 0.15) ** 0.5), 2) if v and v >= 0.5 * self.topo else 0 for v in f]

    def fechar(self):
        for s in self.streams:
            try:
                s.stop()
                s.close()
            except Exception:
                pass
        self.streams = []


def calibrar(sd, nome_entrada, nome_saida, mostrar, baixar, segundos=10):
    """Ouve a pessoa cantando forte e acha o volume certo do microfone. Devolve dict(ok, ganho, motivo)."""
    recarregar(sd)
    ent, _ = resolver(sd, nome_entrada, nome_saida)
    info = sd.query_devices(ent)
    picos, cortes, agora = [], [], [0.0, 0, 0]

    def ouvir(x, q, t, status):
        a = np.abs(para_float(x))
        agora[0] = max(agora[0], float(a.max()))
        agora[1] += int((a > 0.985).sum())
        agora[2] += q

    baixou, s, erro = 0.0, None, None
    for tipo, extra in (("int16", sd.WasapiSettings(exclusive=True)), ("float32", sd.WasapiSettings(auto_convert=True))):
        try:
            s = sd.InputStream(device=ent, samplerate=48000, channels=min(2, info["max_input_channels"]), dtype=tipo,
                               extra_settings=extra, callback=ouvir)
            s.start()
            break
        except Exception as e:
            s, erro = None, e
    if s is None:
        raise ErroDeSom(f"Não consegui abrir o microfone para calibrar. ({erro})")
    try:
        for i in range(segundos * 10):
            time.sleep(0.1)
            p, c, n = agora
            agora[:] = [0.0, 0, 0]
            picos.append(p)
            cortes.append(c / max(1, n))
            mostrar(dict(p=(i + 1) / segundos / 10, nivel=p, estoura=cortes[-1] > 0.01))
            # estourando ja no comeco: baixa a sensibilidade no Windows, uma vez so, e recomeca a medir
            if not baixou and len(cortes) > 15 and np.mean(np.array(cortes[-15:]) > 0.01) > 0.4:
                baixou = baixar(info["name"], 12) or 0.01
                picos, cortes = [], []
    finally:
        s.stop()
        s.close()
    picos, cortes = np.array(picos), np.array(cortes)
    forte = picos > 0.02
    if forte.sum() < 8:
        return dict(ok=False, motivo="Quase não ouvi você. Chegue o microfone na boca e cante forte.")
    pico = float(np.percentile(picos[forte], 90))
    if np.mean(cortes[forte] > 0.01) > 0.1:
        return dict(ok=False, motivo="O microfone ainda está estourando. Abaixe o botão de volume que fica nele e calibre de novo.")
    return dict(ok=True, ganho=round(float(np.clip(0.8 / pico, 0.5, 8)), 2), pico=round(pico, 3), baixou=round(baixou, 1))
