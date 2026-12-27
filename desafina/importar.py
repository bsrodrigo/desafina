"""Prepara uma musica. Roda num processo separado, com prioridade baixa.

Uso interno: python -m desafina.importar <pasta da musica>
Le pedido.json, grava instrumental.flac, voz.flac, melodia.json, letra.json e info.json,
e escreve o andamento na saida, uma linha JSON por vez.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from importlib import metadata
from pathlib import Path

import numpy as np

from . import afinacao, alinhar, letra, separar

MAXIMO = 12 * 60
VERSAO = 5          # muda quando a analise melhora: as musicas antigas sao refeitas sozinhas


_enderecos = socket.getaddrinfo


def _ipv4_antes(*a, **k):
    """Em muita internet de casa o IPv6 existe mas nao responde, e cada pedido espera 20 s antes de tentar o IPv4."""
    return sorted(_enderecos(*a, **k), key=lambda x: x[0] != socket.AF_INET)


socket.getaddrinfo = _ipv4_antes


class Falha(Exception):
    """Erro com texto pronto para mostrar."""


def _ceder(cantando, agora=[False]):
    """Com alguem cantando, a importacao fica com um quarto do processador: o som nao pode engasgar."""
    if cantando == agora[0] or os.name != "nt":
        return
    agora[0] = cantando
    try:
        import ctypes
        k, dele, tudo = ctypes.windll.kernel32, ctypes.c_size_t(), ctypes.c_size_t()
        k.GetCurrentProcess.restype = ctypes.c_void_p
        eu = ctypes.c_void_p(k.GetCurrentProcess())
        if not k.GetProcessAffinityMask(eu, ctypes.byref(dele), ctypes.byref(tudo)):
            return
        bits = [i for i in range(64) if tudo.value >> i & 1]
        usa = bits[-max(1, len(bits) // 4):] if cantando else bits
        k.SetProcessAffinityMask(eu, ctypes.c_size_t(sum(1 << i for i in usa)))
    except Exception:
        pass


def avisar(passo, p, texto=None):
    print(json.dumps(dict(passo=passo, p=round(float(p), 3), texto=texto)), flush=True)
    cantando = bool(os.environ.get("DESAFINA_CANTANDO") and os.path.exists(os.environ["DESAFINA_CANTANDO"]))
    _ceder(cantando)
    if cantando:
        time.sleep(0.3)         # tem gente cantando: deixa a placa de video livre para a tela


def _baixar_youtube(url, pasta):
    import yt_dlp

    def gancho(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d.get("status") == "downloading" and total:
            avisar(0, min(0.9, d["downloaded_bytes"] / total))
    motores = {}
    for nome in ("deno", "node"):
        aqui = Path(sys.executable).parent
        achou = shutil.which(nome, path=os.pathsep.join([str(aqui), str(aqui / "Scripts"), os.environ.get("PATH", "")]))
        if achou:
            motores[nome] = {"path": achou}
    op = dict(format="bestaudio/best", noplaylist=True, quiet=True, no_warnings=True, noprogress=True,
              outtmpl=str(pasta / "original.%(ext)s"), progress_hooks=[gancho], logtostderr=True)
    if motores:
        op["js_runtimes"] = motores
    with yt_dlp.YoutubeDL(op) as y:
        info = y.extract_info(url, download=False)
        if info.get("is_live") or not info.get("duration"):
            raise Falha("Esse link é uma transmissão ao vivo. Use o link de uma música.")
        print(json.dumps(dict(titulo=info.get("title") or url)), flush=True)
        if PLAYBACK.search(info.get("title") or ""):
            raise Falha(SEM_VOZ)
        if info["duration"] > MAXIMO:
            raise Falha("Esse vídeo passa de 12 minutos. Use o link de uma música só.")
        y.process_ie_result(info, download=True)
    arq = next((a for a in pasta.glob("original.*") if a.suffix != ".part"), None)
    if not arq:
        raise Falha("O YouTube não entregou o áudio desse vídeo.")
    return arq, info


class Pesquisa:
    """Pesquisa no YouTube, sem chave e sem abrir o site. Vai dando os resultados aos poucos, conforme a tela desce."""

    def __init__(self, texto):
        self.texto, self.achados, self.vistos, self.acabou = texto, None, set(), False
        self.trava = threading.Lock()

    def mais(self, quantos=20):
        with self.trava:
            if self.achados is None:
                import yt_dlp
                y = yt_dlp.YoutubeDL(dict(quiet=True, no_warnings=True, noprogress=True, logtostderr=True, socket_timeout=12))
                self.achados = iter((y.extract_info(f"ytsearchall:{self.texto}", download=False, process=False) or {}).get("entries") or [])
            lista, olhou = [], 0
            try:
                while len(lista) < quantos and olhou < quantos * 4:
                    v = next(self.achados, None)
                    if v is None:
                        self.acabou = True
                        break
                    olhou += 1
                    lista += [x for x in servem([v]) if x["v"] not in self.vistos]
                    self.vistos.update(x["v"] for x in lista)
            except Exception:
                self.achados = None         # a internet caiu no meio: a proxima vez comeca de novo e pula os ja vistos
                if not lista:
                    raise
            return lista


def servem(achados):
    """So o que da para preparar aqui."""
    lista = []
    for v in achados:
        dur, titulo = v.get("duration"), v.get("title") or ""
        if not dur or not 40 <= dur <= MAXIMO or v.get("live_status") == "is_live" or PLAYBACK.search(titulo):
            continue
        if not re.fullmatch(r"[\w-]{11}", v.get("id") or ""):
            continue
        lista.append(dict(v=v["id"], titulo=titulo, canal=v.get("channel") or v.get("uploader") or "", duracao=round(dur),
                          vistas=v.get("view_count")))
    return lista


def baixar(url, pasta):
    """Baixa o audio; se falhar, atualiza o yt-dlp e tenta mais uma vez."""
    try:
        return _baixar_youtube(url, pasta)
    except Falha:
        raise
    except Exception as e:
        print(f"primeira tentativa: {e}", file=sys.stderr)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "yt-dlp[default]", "deno"],
                   stdout=sys.stderr, check=False)
    codigo = ("import sys,json;from pathlib import Path;from desafina import importar as i;"
              "a,n=i._baixar_youtube(sys.argv[1],Path(sys.argv[2]));"
              "print('RESULTADO'+json.dumps([str(a),{k:n.get(k) for k in "
              "('title','track','artist','uploader','channel','thumbnail','duration')}]))")
    r = subprocess.run([sys.executable, "-c", codigo, url, str(pasta)], capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    for ln in r.stdout.splitlines():
        if ln.startswith("RESULTADO"):
            a, info = json.loads(ln[9:])
            return Path(a), info
    print(r.stderr[-2000:], file=sys.stderr)
    proprio = re.search(r"importar\.Falha: (.+)", r.stderr)
    if proprio:
        raise Falha(proprio[1])
    raise Falha("Não consegui baixar esse vídeo. Confira o link e a internet, ou use um arquivo de música.")


def decodificar(arq):
    """Qualquer formato de audio -> (2, n) a 44100 Hz."""
    import imageio_ffmpeg
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(arq), "-vn", "-f", "f32le",
                        "-ac", "2", "-ar", str(separar.TAXA), "-"], capture_output=True)
    x = np.frombuffer(r.stdout[:len(r.stdout) // 8 * 8], np.float32).reshape(-1, 2).T.copy()
    if x.shape[1] < separar.TAXA * 5:
        raise Falha("Não consegui ler o áudio desse arquivo.")
    return x[:, :separar.TAXA * MAXIMO]


def gravar(arq, obj):
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    for vez in range(6):
        try:
            os.replace(tmp, arq)
            return
        except PermissionError:   # no Windows, o antivirus as vezes segura o arquivo por um instante
            if vez == 5:
                raise
            time.sleep(0.05 * (vez + 1))


PLAYBACK = re.compile(r"\b(play\s*back|karaok[eê]|instrumental|sem voz|backing track)\b", re.I)


def ler(arq):
    return json.loads(arq.read_text(encoding="utf-8"))


def gravar_som(arq, x):
    import soundfile as sf
    tmp = arq.with_name(arq.stem + ".novo.flac")
    sf.write(tmp, np.clip(x.T, -1, 1), separar.TAXA, subtype="PCM_16")
    os.replace(tmp, arq)


SEM_VOZ = ("Esse vídeo é um playback: a voz de quem canta não está nele, então não dá pra saber a melodia. "
           "Cole o link da versão cantada. O Desafina tira a voz sozinho.")


def ligar_placa(modelos):
    """Deixa a separacao rodar na placa de video. E um pacote a parte (25 MB), para nao mexer no resto do programa."""
    if os.name != "nt" or os.environ.get("DESAFINA_SEM_PLACA"):
        return
    try:
        metadata.version("onnxruntime-directml")
        return              # o instalador ja traz a versao que usa a placa
    except metadata.PackageNotFoundError:
        pass
    lugar = modelos.parent / "placa_video"
    if not (lugar / "onnxruntime").exists() and not (lugar / "tentei").exists():
        avisar(0, 0, "Preparando a placa de vídeo (só na primeira vez)")
        lugar.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--target", str(lugar),
                            "onnxruntime-directml"], stdout=sys.stderr, check=False)
        if r.returncode:
            (lugar / "tentei").touch()
    if (lugar / "onnxruntime").exists():
        sys.path.insert(0, str(lugar))


class Buscando:
    """Procura a letra na internet enquanto a voz e separada. O que achou fica guardado para a segunda etapa."""

    def __init__(self, pasta, info):
        self.arq, self.info, self.opcoes, self.erro = pasta / "opcoes.json", dict(info), [], None
        self.fio = threading.Thread(target=self._buscar, daemon=True)
        self.fio.start()

    def _buscar(self):
        try:
            self.opcoes = ler(self.arq)
            return
        except (OSError, ValueError):
            pass
        try:
            i = self.info
            self.opcoes = letra.candidatas(i["nome"], i["artista"], i.get("titulo"), i["duracao"])
            if self.opcoes:
                gravar(self.arq, self.opcoes)
        except Exception as e:
            print(f"letra: {e}", file=sys.stderr)

    def pegar(self):
        self.fio.join(90)
        return self.opcoes


def fazer_letra(pasta, info, colada=None, manter=False, busca=None, rapido=False):
    """Acha a letra (ou usa a que a pessoa colou), poe no tempo e refaz as notas. Devolve quanto dela encaixou.
    manter: se nao achar nada que sirva, deixa a letra que ja estava.
    rapido: nunca mostra letra escrita de ouvido, que nessa hora sai quase em outra lingua. Sem a certa, so as notas."""
    d = np.load(pasta / "analise.npz")
    e, c, alfabeto = d["chances"].astype(np.float32), d["curva"], alinhar.Alfabeto()
    ouvidas = json.loads(str(d["palavras"])) if "palavras" in d else []
    if colada:
        linhas = [x.strip() for x in re.sub(r"\[[^\]]*\]", "", colada).splitlines() if x.strip()]
        opcoes = [dict(linhas=linhas, tempos=None, dif=0, nome="", artista="")]
    else:
        try:
            opcoes = busca.pegar() if busca else letra.candidatas(info["nome"], info["artista"], info.get("titulo"), info["duracao"])
        except Exception as e_:
            print(f"letra: {e_}", file=sys.stderr)
            opcoes = []
        if not opcoes and not info.get("rascunho") and (pasta / "letra.json").exists():     # sem internet: vale a letra que ja estava aqui
            antes = [v["texto"] for v in ler(pasta / "letra.json")["versos"] if v["texto"] != "♪"]
            if len(antes) >= 4:
                opcoes = [dict(linhas=antes, tempos=None, dif=0, nome="", artista="")]
    vozeado = ~np.isnan(c)
    achada, versos, quanto = letra.escolher(opcoes, e, alfabeto, vozeado)
    print(f"letra: {len(opcoes)} opcoes, encaixe {quanto:.2f}, versos {len(versos)} de {len(achada['linhas']) if achada else 0}",
          file=sys.stderr)
    if not colada and quanto < 0.6:
        # entendeu pouco (comum na etapa rapida): se a letra e mesmo desta musica, vale ela, na hora marcada
        certa, no_tempo = letra.pelo_relogio(opcoes, vozeado, versos, achada, f"{info.get('titulo') or ''} {info['artista']} {info['nome']}")
        if certa and len(no_tempo) > len(versos):
            achada, versos, quanto = certa, no_tempo, max(quanto, 0.5)
            print(f"letra: pela hora marcada, versos {len(versos)} de {len(certa['linhas'])}", file=sys.stderr)
        elif achada and not achada["outra"] and quanto >= 0.35 and len(versos) >= 0.6 * len(achada["linhas"]):
            quanto = max(quanto, 0.5)
    info["rascunho"] = False if not manter else info.get("rascunho", False)
    if achada and quanto >= (0.3 if colada else 0.5):
        info["rascunho"] = False
        if not colada:
            versos = letra.completar_ouvindo(versos, ouvidas, opcoes, e, alfabeto)
        tela = letra.em_versos(versos, vozeado, info["duracao"])
        ns = afinacao.completar(c, afinacao.notas_da_letra(c, *letra.silabas(versos, info["duracao"])))
        tela = letra.com_vocalise(tela, ns)
        if not colada and letra.trocados(info["nome"], info["artista"], [(o["nome"], o["artista"]) for o in opcoes]):
            info["nome"], info["artista"] = info["artista"], info["nome"]
        if not colada and achada["nome"] and not achada.get("outra"):
            novo = re.sub(r"\s*[\(\[].*?[\)\]]|\s+-\s+.*$", "", achada["nome"]).strip()
            # o nome da internet so vale se for a mesma musica do titulo (as vezes vem trocado com o do artista)
            if novo and letra.simples(novo) != letra.simples(info["artista"]) and (
                    letra.simples(novo) in letra.simples(info["nome"]) and novo != novo.upper()):
                info["nome"] = novo
            # outra gravacao da mesma musica: o cantor pode ser outro, entao fica o nome que veio do video
            if achada["dif"] < 4 or letra.simples(achada["artista"]) in letra.simples(info.get("titulo") or ""):
                info["artista"] = achada["artista"] or info["artista"]
    elif manter:
        return quanto
    else:     # nao achou a letra pronta: escreve de ouvido e avisa para conferir; se nada foi entendido, so as notas
        linhas, tempos = ([], []) if rapido else letra.rascunho(ouvidas)
        versos = alinhar.encaixar(e, alfabeto, linhas, tempos, vozeado)[0] if linhas else []
        tela = letra.em_versos(versos, vozeado, info["duracao"]) if versos else []
        ns = afinacao.completar(c, afinacao.notas_da_letra(c, *letra.silabas(versos, info["duracao"]))) if versos else afinacao.notas_soltas(c)
        tela = letra.com_vocalise(tela, ns) if tela else []
        info["rascunho"] = bool(tela)
    alvo = np.where(np.isnan(afinacao.curva_das_notas(ns, len(c))), np.nan, c)
    gravar(pasta / "melodia.json", dict(curva=[None if np.isnan(v) else round(float(v), 2) for v in alvo], notas=ns))
    gravar(pasta / "letra.json", dict(versos=tela, ajuste=0))
    info["tem_letra"], info["encaixe"] = bool(tela), round(float(quanto), 2)
    return quanto


def analisar(pasta, modelos, mix, voz, info, busca, rapido=False):
    """Da voz separada em diante: voz principal, letra no tempo e melodia.

    rapido: pula a voz principal e a segunda leitura da letra. Ja da para cantar; o resto e feito depois, por cima.
    """
    antes = None
    if rapido:
        principal, so_coral = voz, True
    else:
        modelo = separar.garantir_modelo(modelos, separar.PRINCIPAL)
        de = 0 if info.get("previa") else 0.6
        principal, _ = separar.separar(voz, modelo, separar.PRINCIPAL, lambda p: avisar(1, de + p * (1 - de)), guarda=pasta / "meio_solo")
        so_coral = float((principal ** 2).sum()) < 0.12 * float((voz ** 2).sum())
        if so_coral:     # ninguem canta sozinho: a melodia passa a ser a do coral
            principal = voz
        if info.get("previa"):
            with np.load(pasta / "analise.npz") as d:
                antes = (d["chances"], d["escuta"]) if "escuta" in d else None
    tem = (modelos / "alinhador").exists()
    modelo = alinhar.garantir(modelos, lambda p: avisar(2, p * 0.4, None if tem else "Baixando o leitor de letra (só na primeira vez)"))
    x = afinacao._reamostrar(voz.mean(axis=0), separar.TAXA)
    solo = afinacao._reamostrar(principal.mean(axis=0), separar.TAXA)
    e, _, ouvidas, escuta = alinhar.chances(x, modelo, lambda p: avisar(2, 0.4 + p * 0.6), solo=solo, rapido=rapido, antes=antes)
    avisar(3, 0.1)
    c = afinacao.curva_principal(principal.mean(axis=0), separar.TAXA)
    if not so_coral:
        c = afinacao.juntar_curvas(c, afinacao.curva_principal(voz.mean(axis=0), separar.TAXA))
    if np.count_nonzero(~np.isnan(c)) < 500:
        raise Falha("Não achei voz cantada nessa música. Se for um playback, use o link da versão cantada.")
    tmp = pasta / "analise.tmp.npz"
    np.savez_compressed(tmp, chances=e.astype(np.float16), curva=c, escuta=escuta.astype(np.float32),
                        palavras=json.dumps(ouvidas, ensure_ascii=False))
    os.replace(tmp, pasta / "analise.npz")
    colada = None
    if info.get("colada"):      # a letra que a pessoa colou ou corrigiu vale mais que a da internet
        colada = "\n".join(v["texto"] for v in ler(pasta / "letra.json")["versos"] if v["texto"] != "♪") or None
    fazer_letra(pasta, info, colada, busca=busca, rapido=rapido)
    if (pasta / "info.json").exists():      # o nome ja apareceu na tela, e pode ter sido corrigido enquanto isto rodava
        agora = ler(pasta / "info.json")
        info["nome"], info["artista"] = agora["nome"], agora["artista"]
    # o coral continua no fundo; so a voz principal sai para a pessoa cantar
    gravar_som(pasta / "voz.flac", principal)
    gravar_som(pasta / "instrumental.flac", mix - principal)
    info["versao"] = VERSAO
    info["previa"] = rapido
    for velho in ("playback", "origem_letra"):
        info.pop(velho, None)
    gravar(pasta / "info.json", info)  # por ultimo: e o sinal de que a musica esta pronta
    for resto in pasta.glob("meio_*"):
        try:
            resto.unlink()
        except OSError:
            pass
    if not rapido:
        (pasta / "opcoes.json").unlink(missing_ok=True)
    avisar(3, 1)


def refazer(pasta, modelos):
    """Musica da etapa rapida, ou preparada por uma versao antiga: melhora sem baixar de novo."""
    import soundfile as sf
    avisar(0, 1)
    voz, inst = (sf.read(pasta / f"{n}.flac", dtype="float32", always_2d=True)[0].T for n in ("voz", "instrumental"))
    info = ler(pasta / "info.json")
    if "titulo" not in info and info.get("url"):
        try:
            u = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(info["url"], safe="")
            with urllib.request.urlopen(u, timeout=15) as r:
                info["titulo"] = json.load(r)["title"]
        except Exception as e:
            print(f"titulo: {e}", file=sys.stderr)
    mix, busca = voz + inst, Buscando(pasta, info)
    if info.get("previa"):         # aqui o voz.flac ainda tem todas as vozes
        analisar(pasta, modelos, mix, voz, info, busca)
        return
    # o voz.flac guardado e so a voz principal: separa de novo para ter o coral tambem
    modelo = separar.garantir_modelo(modelos, separar.VOZ)
    voz, _ = separar.separar(mix, modelo, separar.VOZ, lambda p: avisar(1, p * 0.6), guarda=pasta / "meio_voz")
    analisar(pasta, modelos, mix, voz, info, busca)


def preparar(pasta, modelos):
    if (pasta / "info.json").exists():
        refazer(pasta, modelos)
        return
    pedido = ler(pasta / "pedido.json")
    avisar(0, 0)
    ja = ler(pasta / "baixada.json") if (pasta / "baixada.json").exists() else None
    if ja and (pasta / ja["arquivo"]).exists():        # fechou no meio da outra vez: nao baixa de novo
        arq, titulo, nome, artista = pasta / ja["arquivo"], ja["titulo"], ja["nome"], ja["artista"]
        if pedido.get("url"):
            print(json.dumps(dict(titulo=titulo)), flush=True)
    elif pedido.get("url"):
        arq, meta = baixar(pedido["url"], pasta)
        titulo = meta.get("title") or ""
        nome, artista = letra.limpar_titulo(titulo, meta.get("uploader") or meta.get("channel"))
        if meta.get("track") and meta.get("artist"):
            nome, artista = meta["track"], meta["artist"].split(",")[0]
        if meta.get("thumbnail"):
            try:
                with urllib.request.urlopen(meta["thumbnail"], timeout=20) as r:
                    (pasta / "capa").write_bytes(r.read(5_000_000))
            except Exception as e:
                print(f"capa: {e}", file=sys.stderr)
    else:
        arq, titulo = pasta / pedido["arquivo"], pedido["nome_arquivo"]
        if PLAYBACK.search(titulo):
            raise Falha(SEM_VOZ)
        nome, artista = letra.limpar_titulo(Path(titulo).stem)
    gravar(pasta / "baixada.json", dict(arquivo=arq.name, titulo=titulo, nome=nome, artista=artista))
    mix = decodificar(arq)
    mix *= 0.89 / (float(np.abs(mix).max()) or 1.0)
    avisar(0, 1)
    modelo = separar.garantir_modelo(modelos, separar.VOZ, lambda p: avisar(1, 0, "Baixando o separador de voz (só na primeira vez)"))
    info = dict(nome=nome or "Sem nome", artista=artista or "", titulo=titulo,
                duracao=round(mix.shape[1] / separar.TAXA, 2), url=pedido.get("url"), criada=pedido["criada"])
    busca = Buscando(pasta, info)
    voz, _ = separar.separar(mix, modelo, separar.VOZ, lambda p: avisar(1, p), guarda=pasta / "meio_voz")
    analisar(pasta, modelos, mix, voz, info, busca, rapido=True)
    arq.unlink(missing_ok=True)
    (pasta / "baixada.json").unlink(missing_ok=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    pasta, modelos = Path(sys.argv[1]), Path(sys.argv[2])
    try:
        ligar_placa(modelos)
        preparar(pasta, modelos)
    except Falha as e:
        print(json.dumps(dict(erro=str(e)), ensure_ascii=False), flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
