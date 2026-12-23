"""Uma cantada: toca o instrumental, devolve a voz na caixa, mede a afinacao e pontua."""
import json
import threading
import time

import numpy as np

from . import afinacao, audio
from .placa import ATRASOS, FALHAS, PIOR, PLACA, POS, SECOU, VOL, FILA, memoria, vistas
from .placa import VOZ as FORCA

VOZ = {}        # forca da voz de quem cantou por ultimo neste microfone


class Cantor:
    """Quem canta em um microfone: a nota, a voz na tela e o cuidado com o microfone."""

    def __init__(self, curva, notas, linhas, sons, volta):
        self.pontuador = afinacao.Pontuador(curva, notas, linhas)
        self.cru, self.limpa, self.fala = sons["cru"], sons["limpa"], sons["fala"]
        self.volta = volta
        self.nivel, self.ultimo = 0.0, 0.0
        self.visto, self.estoura, self.pico, self.estouros = 0, 0, 0.0, []
        self.segundos = []          # de cada segundo: quao forte chegou, e se a pessoa cantava

    def soltar(self):
        self.cru = self.limpa = self.fala = None

    def vigiar_estouro(self, ate, taxa):
        """Microfone sensivel demais chega cortado, e isso distorce. Aqui so avisa; quem ajusta e a calibracao."""
        if ate - self.visto < taxa:
            return
        x, self.visto = np.abs(self.cru[self.visto:ate]), ate
        estouro = float((x > 0.985).mean())
        self.pico = max(self.pico, float(x.max()))
        self.estouros.append(estouro)
        self.segundos.append((float(np.percentile(x[::4], 99)), self.nivel > 0.1))
        self.estoura = 4 if estouro > 0.01 else max(0, self.estoura - 1)

    def ouvir(self, quais, centros, taxa):
        """Mede a voz nos instantes pedidos. Devolve os pontos para desenhar."""
        passo, pontos, margem = afinacao.PASSO, [], int(0.03 * taxa)
        a, b = max(0, centros[0] - margem), centros[-1] + margem
        midi, clareza, forca = afinacao.medir_ao_vivo(self.limpa[a:b], taxa, [x - a for x in centros])
        for j, k in enumerate(quais):
            t = k * passo - self.volta   # o que estava tocando quando a pessoa cantou isto
            d = centros[j] // (taxa // 100)
            fala = bool(self.fala[d:d + 2].any()) and clareza[j] > 0.5
            nota, ok = self.pontuador.ouvir(t, midi[j] if fala else np.nan)
            self.nivel += ((min(1.0, (forca[j] / 0.12) ** 0.5) if fala else 0.0) - self.nivel) * 0.4
            if nota is not None:
                pontos.append([round(t, 3), round(nota, 2), ok])
        self.ultimo = quais[-1] * passo - self.volta
        return pontos


class Sessao:
    def __init__(self, pasta, mics, saida, volumes, avisar, registrar=lambda texto: None, pc=None, folga=1, placa=PLACA, batalha=None):
        """mics: um dict(entrada, modo, ganho, vol) por pessoa cantando. vol muda ao vivo, com self.vols.

        batalha: o microfone de cada pessoa. A musica e repartida entre elas, e cada uma pontua so na sua vez."""
        self.pasta, self.avisar, self.placa, self.pc = pasta, avisar, placa, pc
        self.volumes = volumes            # dict vivo: mic, musica, guia (0 a 1)
        self.vols = [m.get("vol", volumes["mic"]) for m in mics]
        mel = json.loads((pasta / "melodia.json").read_text(encoding="utf-8"))
        let = json.loads((pasta / "letra.json").read_text(encoding="utf-8"))
        curva = [np.nan if v is None else v for v in mel["curva"]]
        linhas = [dict(v, a=v["a"] + let["ajuste"], b=v["b"] + let["ajuste"]) for v in let["versos"]]
        self.encerrar = False
        self.parar = threading.Event()
        self.resumo, self.costuma = "", []
        self.chaves = [(m["entrada"], saida) for m in mics]
        self._pausado = False
        self.painel = None
        modo = mics[0]["modo"]
        r = placa.pedir(k="abrir", pasta=str(pasta), saida=saida, volumes=volumes, folga=folga,
                        pc=self._volume_pc(modo["modo"] if modo else ""), notas=[n[:2] for n in mel["notas"]],
                        mics=[dict(m, voz=VOZ.get(c)) for m, c in zip(mics, self.chaves)])
        for x in r["avisos"]:
            registrar(x)
        self.modo, self.taxa, self.n, self.medido = r["modo"], r["taxa"], r["n"], r["medido"]
        self.mem = memoria(r["memoria"])
        self.painel, self.tocou, sons = vistas(self.mem, r["total"], len(mics))
        self.cantores = [Cantor(curva, mel["notas"], linhas, s, v) for s, v in zip(sons, r["voltas"])]
        self.volta = r["voltas"][0]
        self.batalha, self.escala = batalha, []
        if batalha:
            self.escala = self.cantores[0].pontuador.repartir(len(batalha))
            for m, c in enumerate(self.cantores):
                c.pontuador.vezes = [x[:2] for x in self.escala if any(batalha[i] == m for i in x[2])]
        self.atraso_saida = max(0.0, self.volta - r["saida"]) if len(mics) < 2 else r["saida"] + 0.004
        self.fio = threading.Thread(target=self._analisar, daemon=True)
        self.fio.start()

    def _volume_pc(self, modo):
        return (self.pc.fator(modo), self.pc.ganho) if self.pc else (1.0, 1.0)

    def _mandar_volumes(self):
        v = self.volumes
        self.painel[:6] = (v["mic"], v["musica"], v["guia"], *self._volume_pc(self.modo["modo"]), self._pausado)
        self.painel[VOL:VOL + len(self.vols)] = self.vols

    @property
    def pos(self):
        return int(self.painel[POS])

    @property
    def pausado(self):
        return self._pausado

    @pausado.setter
    def pausado(self, v):
        self._pausado = v

    @property
    def falhas(self):
        return int(self.painel[FALHAS] + self.painel[ATRASOS])

    @property
    def tempo(self):
        """O instante da musica que esta saindo da caixa agora."""
        return max(0.0, self.pos / self.taxa - self.atraso_saida)

    def _analisar(self):
        passo = afinacao.PASSO
        k, parado, pos_antes, cs = 2, time.monotonic(), -1, self.cantores
        margem = int(0.03 * self.taxa)
        try:
            while not self.parar.is_set():
                self._mandar_volumes()
                centros, quais, pontos = [], [], [[] for _ in cs]
                while int(k * passo * self.taxa) + margem < self.pos and len(centros) < 60:
                    centros.append(int(k * passo * self.taxa))
                    quais.append(k)
                    k += 1
                if centros:
                    for i, c in enumerate(cs):
                        c.vigiar_estouro(self.pos, self.taxa)
                        pontos[i] = c.ouvir(quais, centros, self.taxa)
                if self.pos != pos_antes or self.pausado:
                    pos_antes, parado = self.pos, time.monotonic()
                elif not self.pausado and self.pos < self.n and time.monotonic() - parado > 3:
                    raise audio.ErroDeSom("O som parou. O microfone ou a caixa foi desconectado?")
                agora = dict(k="t", t=round(self.tempo, 3), pausado=self.pausado, estoura=any(c.estoura for c in cs),
                             c=[self._agora(c, v) for c, v in zip(cs, pontos)])
                if self.batalha:
                    agora["b"] = self._batalha(cs[0].ultimo)
                self.avisar(agora)
                acabou = self.pos >= self.n and not self.pausado
                if self.encerrar or acabou:
                    for i, chave in enumerate(self.chaves):
                        if self.painel[FORCA + i]:           # o proximo pode cantar mais baixo: guarda com folga
                            VOZ[chave] = float(self.painel[FORCA + i]) - 6
                    falhas = self.falhas
                    self.fechar(esperar=False)
                    self.avisar(self._final(None if acabou else cs[0].ultimo, falhas))
                    return
                self.parar.wait(0.03)
        except Exception as e:
            if self.parar.is_set():
                return
            self.fechar(esperar=False)
            texto = str(e) if isinstance(e, audio.ErroDeSom) else f"Deu um erro no som: {e}"
            self.avisar(dict(k="erro_som", erro=texto))

    def _batalha(self, ate=None):
        """De cada pessoa: [pontos, perdidos por cantar na vez do outro]. Quem divide o microfone nao tem como invadir."""
        saida = []
        for i, m in enumerate(self.batalha):
            minhas = [x[:2] for x in self.escala if i in x[2]]
            alheias = [x[:2] for x in self.escala if not any(self.batalha[q] == m for q in x[2])]
            nota, perdeu = self.cantores[m].pontuador.batalha(minhas, alheias, ate)
            saida.append([round(max(0.0, nota - perdeu), 2), round(perdeu)])
        return saida

    def _agora(self, c, pontos):
        """O que a tela precisa saber de um cantor neste instante."""
        p = c.pontuador
        fechadas = p.fechar_notas(c.ultimo)
        o = dict(nivel=round(c.nivel, 3), v=pontos, notas=fechadas, combo=p.combo, bonus=p.bonus)
        if len(self.cantores) < 2:
            return dict(o, pts=p.pontos(c.ultimo))
        pts, parte = p.individual(c.ultimo)
        return dict(o, pts=pts, parte=round(parte, 2))

    def _final(self, ate, falhas):
        ps = [c.pontuador for c in self.cantores]
        if ate is None:
            for p in ps:
                p.fechar_notas(1e9)
            pts, quanto = ps[0].pontos(), 1.0
        else:
            pts, quanto = ps[0].parcial(ate)
        o = dict(k="fim", pts=pts, versos=ps[0].por_linha(1e9 if ate is None else ate), falhas=falhas, quanto=round(quanto, 3),
                 resumo=self.resumo, costuma=self.costuma, combos=[[p.maior, p.bonus] for p in ps])
        if self.batalha:
            o["batalha"] = self._batalha(ate)
        if len(ps) > 1:
            o["cada"] = [dict(pts=a, parte=round(b, 3)) for a, b in (p.individual(ate) for p in ps)]
        return o

    def fechar(self, esperar=True):
        if not esperar and self.parar.is_set():
            return   # alguem ja esta fechando
        self.parar.set()
        if esperar:
            self.fio.join(2)
            self._soltar()
        else:   # chamado pela thread de analise: quem mexe no aparelho e a thread do som
            try:
                audio.FIO.submit(self._soltar).result(5)
            except Exception:
                pass

    def _soltar(self):
        if self.painel is None:
            return
        cada = "; ".join(f"microfone {i + 1}: pico {c.pico:.2f}, estourou {100 * float(np.mean(c.estouros or [0])):.1f}%, "
                         f"fila secou {int(self.painel[SECOU + i])}, com {self.painel[FILA + i]:.0f} ms, delay {c.volta * 1000:.0f} ms"
                         for i, c in enumerate(self.cantores))
        # quanto cada um costuma chegar enquanto canta: um celular acerta o volume por aqui, de uma musica para a outra
        self.costuma = [float(np.median(v)) if len(v := [p for p, canta in c.segundos if canta]) >= 15 else None for c in self.cantores]
        self.resumo = (f"falhas do aparelho {int(self.painel[FALHAS])}, blocos atrasados {int(self.painel[ATRASOS])}, "
                       f"pior bloco {self.painel[PIOR]:.0%} do prazo, bloco {self.modo['bloco']}, {self.modo['modo']}, "
                       f"{self.modo.get('ritmo')}. {cada}")
        self.painel = self.tocou = None
        for c in self.cantores:
            c.soltar()
        try:
            self.mem.close()
        except BufferError:
            pass
        self.placa.pedir(k="fechar", guardar=str(self.pasta.parents[1] / "ultimo-som.flac"))
