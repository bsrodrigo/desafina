"""Letra: acha a certa na internet (LRCLIB, gratuito) e poe cada palavra no tempo. Nunca escreve letra por conta propria."""
import concurrent.futures
import json
import re
import unicodedata
import urllib.parse
import urllib.request

import numpy as np

from . import alinhar
from .afinacao import PASSO

LIXO = re.compile(
    r"\s*[\(\[][^\)\]]*(official|oficial|video|vídeo|clipe|clip|audio|áudio|lyric|letra|legendado|remaster|"
    r"hd|4k|visualizer|ao vivo|live|dvd|karaok|tradu)[^\)\]]*[\)\]]", re.I)


def limpar_titulo(titulo, canal=""):
    """'Artista - Musica (Clipe Oficial)' -> (musica, artista)."""
    t = LIXO.sub("", titulo or "").strip(" -|")
    t = re.split(r"\s+[|•]\s+", t)[0].strip()
    canal = re.sub(r"(\s*-\s*Topic|VEVO|\s+Oficial|\s+Official)$", "", canal or "", flags=re.I).strip()
    partes = re.split(r"\s+[-–—]\s+", t, maxsplit=1)
    if len(partes) == 2:
        a, b = (p.strip(' "“”') for p in partes)
        c, sa, sb = simples(canal), simples(a), simples(b)
        if len(sb) > 3 and sb in c and sa not in c:  # veio invertido: musica - artista
            return a, b
        return b, a
    return t.strip(' "“”'), canal


def ler_lrc(texto):
    """Linhas [segundos, texto] de um arquivo LRC."""
    linhas = []
    for ln in (texto or "").splitlines():
        marcas = re.findall(r"\[(\d+):(\d+(?:[.:]\d+)?)\]", ln)
        corpo = re.sub(r"\[[^\]]*\]|<[^>]*>", "", ln).strip()
        for m, s in marcas:
            linhas.append([int(m) * 60 + float(s.replace(":", ".")), corpo])
    return sorted(linhas, key=lambda x: x[0])


def simples(p):
    """Palavra sem acento, pontuacao nem maiuscula."""
    p = unicodedata.normalize("NFD", p.lower())
    return "".join(c for c in p if c.isalnum())


def _pedir(**q):
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode(q)
    r = urllib.request.Request(url, headers={"User-Agent": "Desafina/1.0 (karaoke caseiro)"})
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)


def trocados(nome, artista, achadas):
    """O titulo do video veio 'Musica - Artista'? Quem responde sao as faixas (nome, artista) que o site de letras tem."""
    n, a = simples(nome), simples(artista)
    if len(n) < 3 or len(a) < 3 or n == a:
        return False
    certo = virado = 0
    for faixa, quem in achadas:
        f, q = simples(re.sub(r"\s*[\(\[].*|\s+-\s+.*", "", faixa or "")), simples(quem or "")
        certo += f == n and a in q
        virado += f == a and n in q
    return virado > 2 * certo


def conferir_troca(nome, artista):
    """O mesmo, para uma musica que ja estava na lista."""
    ls = _pedir(track_name=nome, artist_name=artista)[:20] + _pedir(track_name=artista, artist_name=nome)[:20]
    return trocados(nome, artista, [(x.get("trackName"), x.get("artistName")) for x in ls])


def buscas(nome, artista, titulo):
    """Perguntas a fazer, da mais exata para a mais solta. O canal do video raramente e o artista."""
    limpo = re.sub(r"\.\w{3,4}$", "", titulo or "")
    limpo = " ".join(re.sub(r"[\(\[].*?[\)\]]", " ", LIXO.sub(" ", limpo)).split())
    partes = [p.strip(" \"'") for p in re.split(r"\s+[-–—|•/]+\s+|\|", limpo) if p.strip(" \"'")]
    curto = re.sub(r"\s*[\(\[].*?[\)\]]", "", nome).strip() or nome
    qs = []
    if artista:
        qs.append(dict(track_name=curto, artist_name=artista))
    qs += [dict(q=" ".join(partes)), dict(q=curto)]
    qs += [dict(track_name=p) for p in partes[:3]]
    # titulo sem separador ("Musica Cantora"): tira palavras do fim ate sobrar so o nome da musica
    ps = curto.split()
    qs += [dict(track_name=" ".join(ps[:-n])) for n in (1, 2, 3) if len(ps) - n >= 2]
    vistas, saida = set(), []
    for q in qs:
        chave = json.dumps(q, sort_keys=True).lower()
        if chave not in vistas and all(q.values()):
            vistas.add(chave)
            saida.append(q)
    return saida


def candidatas(nome, artista, titulo, duracao):
    """Letras possiveis, as de duracao parecida primeiro."""
    vistas, saida, falha = set(), [], None
    video = simples(f"{titulo or ''} {nome}")
    fios = concurrent.futures.ThreadPoolExecutor(4)      # o site e lento: pergunta varias de uma vez
    pedidos = [fios.submit(_pedir, **q) for q in buscas(nome, artista, titulo)]
    for pedido in pedidos:
        try:
            achados = pedido.result()
        except Exception as e:
            falha = e
            continue
        for a in achados[:20]:
            lrc = [x for x in ler_lrc(a.get("syncedLyrics")) if x[1]]
            linhas = [x for _, x in lrc] or [x.strip() for x in (a.get("plainLyrics") or "").splitlines() if x.strip()]
            dif = abs((a.get("duration") or 0) - duracao)
            faixa = simples(re.sub(r"\s*[\(\[].*|\s+-\s+.*", "", a.get("trackName") or ""))
            chave = (simples(" ".join(linhas)), round(a.get("duration") or 0))
            if len(linhas) >= 4 and chave not in vistas:
                vistas.add(chave)
                saida.append(dict(linhas=linhas, tempos=[t for t, _ in lrc] or None, dif=dif, outra=not faixa or faixa not in video,
                                  nome=a.get("trackName") or "", artista=a.get("artistName") or ""))
        if sum(not o["outra"] and o["dif"] < 4 and o["tempos"] is not None for o in saida) >= 3:
            break
    fios.shutdown(wait=False, cancel_futures=True)
    if falha and not saida:
        raise falha
    return sorted(saida, key=lambda o: (o["outra"], o["dif"] >= 4, o["tempos"] is None, o["dif"]))[:20]


def escolher(opcoes, e, alfabeto, voz=None):
    """Testa cada letra na voz e fica com a que encaixa melhor. Devolve (opcao, versos, quanto encaixou)."""
    ouvidas = len(alinhar.ouvir_letras(e, alfabeto))
    melhor = (None, [], 0.0)
    for o in opcoes:
        versos, confiavel = alinhar.encaixar(e, alfabeto, o["linhas"], o["tempos"] if o["dif"] < 90 else None, voz)
        certas = sum(v["certeza"] * sum(len(p[3]) for p in v["palavras"]) for v in versos)
        escritas = sum(len(simples(x)) for x in o["linhas"])
        valor = certas / max(1.0, 0.5 * escritas + 0.5 * max(ouvidas, certas)) + (0.05 if confiavel else 0)
        if valor > melhor[2]:
            melhor = (o, versos, valor)
        if confiavel and valor > 0.85:
            break
    return melhor


def _verso(textos, tempos):
    """Preenche o tempo das palavras que nao foram reconhecidas, pelo tamanho delas."""
    tam = [len(p) + 1 for p in textos]
    sabe = [k for k, t in enumerate(tempos) if t is not None]
    t = list(tempos)
    for k in range(sabe[0] - 1, -1, -1):
        t[k] = t[k + 1] - min(0.45, 0.075 * tam[k])
    for a, b in zip(sabe, sabe[1:]):
        soma, total = 0, sum(tam[a:b])
        for k in range(a + 1, b):
            soma += tam[k - 1]
            t[k] = t[a] + (t[b] - t[a]) * soma / total
    for k in range(sabe[-1] + 1, len(t)):
        t[k] = t[k - 1] + min(0.45, 0.075 * tam[k - 1])
    return t


def em_versos(versos, vozeado, fim):
    """Do alinhamento para a tela: versos com inicio e fim de cada palavra."""
    prontos = []
    for v in versos:
        textos = [p[0] for p in v["palavras"]]
        tempos = [p[1] for p in v["palavras"]]
        prontos.append([[w, t] for w, t in zip(textos, _verso(textos, tempos))])
    return finalizar(prontos, vozeado, fim)


def finalizar(versos, vozeado, fim):
    """Da um fim a cada palavra: a proxima palavra ou quando a voz para."""
    v = np.asarray(vozeado, bool)
    planas = [p for ln in versos for p in ln]
    for a, b in zip(planas, planas[1:]):
        b[1] = max(b[1], a[1] + 0.05)
    saida, k = [], 0
    for ln in versos:
        ps = []
        for w, a in ln:
            k += 1
            prox = planas[k][1] if k < len(planas) else fim
            i, j = int(a / PASSO), int(min(prox, a + 12) / PASSO)
            canta = np.where(v[i:j])[0]
            # segue a voz ate a primeira pausa maior que 0,3 s
            if len(canta):
                pausa = np.where(np.diff(canta) > 15)[0]
                ultimo = canta[pausa[0]] if len(pausa) else canta[-1]
                b = a + (ultimo + 1) * PASSO
            else:
                b = a + 0.3
            ps.append([w, round(max(0.0, float(a)), 2), round(float(min(max(b, a + 0.12), max(prox, a + 0.05), fim)), 2)])
        saida.append(dict(a=ps[0][1], b=ps[-1][2], texto=" ".join(p[0] for p in ps), palavras=ps))
    return saida


def pelo_relogio(opcoes, vozeado, versos, dele=None, video=""):
    """Quando pouco se entendeu da voz: a letra certa desta musica, posta na hora que a internet marca para cada verso.

    video: titulo e canal. So a hora nao prova nada (a voz enche quase a musica toda): o nome, o artista e a duracao tem de
    ser os mesmos.
    versos: os que deram para reconhecer da opcao dele; dizem o atraso do video contra a gravacao e ficam onde estao.
    Devolve (opcao, versos), ou (None, []) se nenhuma letra com tempo bate com onde ha canto.
    """
    voz = np.asarray(vozeado, bool)
    soma = np.concatenate([[0], np.cumsum(voz)])
    canta = lambda a, b: (soma[min(len(voz), max(0, int(b / PASSO)))] - soma[min(len(voz), max(0, int(a / PASSO)))]) * PASSO / max(0.1, b - a)
    for o in opcoes:
        quem = simples(re.split(r"\s*(?:,|&| e | feat| ft|/)", o.get("artista") or "", maxsplit=1, flags=re.I)[0])
        if o.get("outra") or not o["tempos"] or o["dif"] >= 5 or len(quem) < 3 or quem not in simples(video):
            continue
        ts = np.asarray(o["tempos"], float)
        fins = np.append(ts[1:], ts[-1] + 5)
        fins = np.minimum(fins, ts + np.array([1.0 + 0.16 * len(x) for x in o["linhas"]]))
        nota = lambda d: float(np.mean([canta(a + d, b + d) for a, b in zip(ts, fins)])) - 0.012 * abs(d)
        d = max(np.arange(-8, 8.1, 0.25), key=nota)
        sabidos = {}
        if o is dele:
            for v in versos:
                if v["certeza"] > 0.6:
                    x = alinhar._inicio(v)
                    k = min((k for k, linha in enumerate(o["linhas"]) if linha == v["texto"]), key=lambda k: abs(ts[k] + d - x), default=None)
                    if k is not None and abs(ts[k] + d - x) < 4 and k not in sabidos:
                        sabidos[k] = v
            if len(sabidos) >= 3:
                d = float(np.median([alinhar._inicio(v) - ts[k] for k, v in sabidos.items()]))
        if nota(d) < 0.45:             # a voz nao esta onde esta letra diz: e outra versao da musica
            continue
        saida = []
        for k, linha in enumerate(o["linhas"]):
            v = sabidos.get(k)
            if v is None or abs(alinhar._inicio(v) - ts[k] - d) > 1.5:
                a = max(0.0, ts[k] + d)
                b = min(len(voz) * PASSO, ts[k + 1] + d if k + 1 < len(ts) else a + 6)
                v = alinhar._repartir(linha, voz, a, b) if b > a else None
            if v:
                saida.append(v)
        if len(saida) >= 0.6 * len(ts):
            return o, sorted(saida, key=alinhar._inicio)
    return None, []


def frases_ouvidas(palavras, pausa=0.7, maximo=8):
    """Junta as palavras ouvidas em versos, pelas pausas de quem canta. Devolve [[palavras...]]."""
    frases = []
    for p in palavras:
        u = frases[-1] if frases else None
        if u and p[1] - u[-1][2] < pausa and len(u) < maximo:
            u.append(p)
        else:
            frases.append([p])
    return frases


def rascunho(palavras):
    """Letra escrita de ouvido, para a pessoa conferir. Devolve (linhas, tempos); vazias se quase nada foi entendido."""
    boas = [p for p in palavras if p[3] > 0.45]
    frases = [f for f in frases_ouvidas(boas) if sum(len(p[0]) for p in f) >= 4]
    if sum(len(f) for f in frases) < 12:
        return [], []
    linhas = [" ".join(p[0] for p in f) for f in frases]
    return [x[0].upper() + x[1:] for x in linhas], [f[0][1] for f in frases]


def _perto(a, b):
    """Uma letra de diferenca no maximo (duas em palavra comprida)."""
    if abs(len(a) - len(b)) > 2:
        return False
    linha = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        antes, linha[0] = linha[0], i
        for j, y in enumerate(b, 1):
            antes, linha[j] = linha[j], min(linha[j] + 1, linha[j - 1] + 1, antes + (x != y))
    return linha[-1] <= (0 if len(b) < 4 else 1 if len(b) < 8 else 2)


def completar_ouvindo(versos, palavras, opcoes, e, alfabeto):
    """Trecho cantado que a letra escolhida nao tem: escreve o que se ouve, se as palavras forem conhecidas.

    Conhecida e a palavra que aparece em alguma letra achada para esta musica; a grafia certa vem de la.
    """
    grafia = {}
    for o in opcoes:
        for linha in o["linhas"]:
            for p in linha.split():
                p = p.strip(".,!?;:()\"“”…")
                if simples(p):
                    grafia.setdefault(simples(p), p.lower())
    ocupado = [(alinhar._inicio(v), alinhar._fim(v)) for v in versos]
    livres = [p for p in palavras if not any(a - 0.2 <= (p[1] + p[2]) / 2 <= b + 0.2 for a, b in ocupado)]
    novos = []
    for f in frases_ouvidas(livres):
        certas = []
        for p in f:
            x = simples(p[0])
            certas.append(grafia.get(x) or next((g for k, g in grafia.items() if _perto(x, k)), None) if x else None)
        achadas = [c for c in certas if c]
        if len(achadas) < 3 or len(achadas) < 0.7 * len(f):
            continue
        linha = " ".join(achadas)
        v = alinhar.no_trecho(e, alfabeto, linha[0].upper() + linha[1:], f[0][1] - 0.4, f[-1][2] + 0.6)
        if v:
            novos.append(v)
    return sorted(versos + novos, key=alinhar._inicio)


def com_vocalise(versos, ns):
    """Trecho comprido de melodia sem palavra (oh, ah, voz esticada): entra um verso so com a nota musical."""
    saida, livres = list(versos), []
    for a, b, _ in ns:
        if any(v["a"] - 0.1 <= a < v["b"] for v in versos):
            continue
        if livres and a - livres[-1][1] < 1.5 and not any(livres[-1][1] <= v["a"] < b for v in versos):
            livres[-1][1] = b
        else:
            livres.append([a, b])
    for a, b in livres:
        if b - a >= 1.5:
            saida.append(dict(a=a, b=b, texto="♪", palavras=[["♪", a, b]]))
    return sorted(saida, key=lambda v: v["a"])


def silabas(versos, fim):
    """Inicio e fim (segundos) de cada silaba cantada, para tirar uma nota de cada uma."""
    inicios, fins = [], []
    for n, v in enumerate(versos):
        proprio = []
        for palavra, a, _, letras in v["palavras"]:
            if a is None:
                continue
            pos, k = {}, 0
            for x in letras:
                while k < len(palavra) and palavra[k] != x[0]:
                    k += 1
                pos[k] = x
                k += 1
            cortes = alinhar.silabas(palavra) + [len(palavra)]
            for i, j in zip(cortes, cortes[1:]):
                q = [pos[x] for x in range(i, j) if x in pos]
                if q:
                    proprio.append((q[0][1], q[-1][2]))
        inicios += [a for a, _ in proprio]
        fins += [b for _, b in proprio]
    ordem = np.argsort(inicios)
    inicios, fins = np.array(inicios)[ordem], np.array(fins)[ordem]
    # a silaba dura ate a proxima, ou enquanto a voz seguir (no maximo 12 s)
    return inicios, np.minimum(np.append(inicios[1:], fim), inicios + 12)
