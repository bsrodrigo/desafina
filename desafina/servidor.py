"""Servidor local do Desafina: so atende este computador."""
import asyncio
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import time
import traceback
from collections import Counter
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlsplit

from aiohttp import WSMsgType, web

from . import ESCONDIDO, PYTHON, VERSAO
from .afinacao import PASSO
from .letra import conferir_troca
from .volume_pc import VolumePC
from . import atualizar, audio, ensaio, importar, motor, pacote, placa

UI = Path(__file__).parent / "ui"
AUDIO = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".webm", ".mp4", ".aac", ".wma"}


def video_do_youtube(texto):
    """Aceita os formatos de link do YouTube e devolve um endereco limpo (ou None)."""
    texto = (texto or "").strip()
    u = urlsplit(texto if "://" in texto else "https://" + texto)
    casa = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.").removeprefix("music.")
    v = None
    if casa == "youtu.be":
        v = u.path.strip("/").split("/")[0]
    elif casa == "youtube.com":
        v = parse_qs(u.query).get("v", [None])[0]
        if not v and (m := re.match(r"/(?:shorts|embed|live)/([^/]+)", u.path)):
            v = m[1]
    return f"https://www.youtube.com/watch?v={v}" if v and re.fullmatch(r"[\w-]{11}", v) else None


GANHO_CELULAR = 4.0         # o microfone do celular, sem os tratamentos dele, chega baixo


class App:
    def __init__(self, sd, dados):
        self.sd, self.dados = sd, dados
        self.musicas, self.modelos = dados / "musicas", dados / "modelo"
        self.musicas.mkdir(parents=True, exist_ok=True)
        for a in dados.glob("pacote-*.tmp"):
            a.unlink(missing_ok=True)
        self.cfg = dict(entrada=None, saida=None, volumes=dict(mic=0.55, musica=0.75, guia=0.0), modo=None,
                        ganho_mic=1.0, folga=0, auto=True, mics={}, vozes={}, manuais=[], chega={}, teto={}, ensaios=[], calmas=0, paciencia=2, visto=None)       # mics: ajuste e calibracao de cada microfone, pelo nome
        lido = self.ler("config.json", {})
        self.cfg.update({k: v for k, v in lido.items() if k in self.cfg})
        if lido and "auto" not in lido:             # quem usava o do meio passa para o automatico, que comeca no menor delay
            self.cfg["auto"] = self.cfg["folga"] == 1
            if self.cfg["auto"]:
                self.cfg["folga"] = 0
        if not lido:                 # primeira vez que abre: nao ha novidade para contar
            self.cfg["visto"] = VERSAO
            self.salvar_cfg()
        self.nova, self.baixando = None, False
        self.abriu, self.perguntou = asyncio.Event(), 0.0
        self.escuta = None
        if audio.embutido(self.cfg["entrada"] or (self.cfg["modo"] or {}).get("nome_entrada")):       # antes, o do notebook podia ser o escolhido
            self.cfg["entrada"], self.cfg["modo"], self.cfg["ganho_mic"] = None, None, 1.0
        self.cfg["mics"] = {n: m for n, m in self.cfg["mics"].items() if not audio.embutido(n)}
        self.cfg["volumes"] = {**dict(mic=0.55, musica=0.75), **self.cfg["volumes"], "guia": 0.0}
        self.notas = self.ler("pontuacoes.json", {})
        self.pesquisa, self.pesquisas = None, self.ler("pesquisas.json", [])
        self.vezes = self.ler("vezes.json", None)          # quantas vezes cada musica foi cantada
        if self.vezes is None:
            try:
                antes = (dados / "som.log").read_text(encoding="utf-8")
            except OSError:
                antes = ""
            self.vezes = dict(Counter(re.findall(r" cantou ([0-9a-f]{12}):", antes)))
        self.ws, self.andamento = set(), {}
        guardada = self.ler("fila.json", {})
        self.ordem, self.pausadas = list(guardada.get("ordem") or []), set(guardada.get("pausadas") or [])
        self.mexeu, self.trocar, self.sem_placa = asyncio.Event(), False, False
        self.cantando = dados / "cantando"
        self.cantando.unlink(missing_ok=True)
        self.sessao = self.tocando = self.ultima = self.processo = self.fazendo = None
        self.acabou = self.viu_janela = False
        self.ajustando = False
        self.celulares, self.hub, self.convite, self.trava_hub = [], None, None, asyncio.Lock()
        self.quem_batalha, self.vez_dita, self.acertados, self.avisou = [], {}, set(), {}
        self.medidas, self.medidas_antes, self.aparelhos, self.wifi = {}, {}, {}, ""
        (dados / "celulares.json").unlink(missing_ok=True)
        self.quais = []             # os microfones da musica que esta tocando
        self.de_fato = None         # o microfone que toca quando o escolhido nao existe, ou ninguem escolheu ainda
        self.trava = asyncio.Lock()
        self.pc = VolumePC(self.anotar)
        self.pc.nome = self.cfg["saida"]

    # --- arquivos
    def ler(self, nome, padrao):
        try:
            return json.loads((self.dados / nome).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return padrao

    def gravar(self, nome, obj):
        importar.gravar(self.dados / nome, obj)

    def pasta(self, i):
        p = self.musicas / str(i)
        if not re.fullmatch(r"[0-9a-f]{12}", str(i)) or not p.is_dir():
            raise web.HTTPNotFound(text="Música não encontrada")
        return p

    # --- estado para a tela
    def estado(self):
        lista = []
        for p in self.musicas.iterdir():
            if (p / "info.json").exists():
                info = json.loads((p / "info.json").read_text(encoding="utf-8"))
                rk = self.ranking(p.name)
                lista.append(dict(id=p.name, v=(info.get("url") or "")[-11:], nome=info["nome"], artista=info["artista"], duracao=info["duracao"],
                                  tem_letra=info["tem_letra"], rascunho=info.get("rascunho", False), previa=info.get("previa", False), capa=(p / "capa").exists(), criada=info["criada"], vezes=self.vezes.get(p.name, 0),
                                  recorde=rk[0] if rk else None))
        # as mais cantadas primeiro; antes delas, as que chegaram hoje e ninguem cantou ainda
        novas = time.time() - 86400
        lista.sort(key=lambda m: (not (m["vezes"] == 0 and m["criada"] > novas), -m["vezes"], -m["criada"]))
        return dict(k="estado", pc=dict(v=self.pc.nivel, mudo=self.pc.mudo), codigo=self.codigo, versao=self.versao, nova=self.aviso_nova(), novidades=self.novidades(), **self.ajustes(), musicas=lista, importando=self.na_fila(), volumes=self.cfg["volumes"],
                    modo=self.cfg["modo"], nomes=sorted({n["nome"] for v in self.notas.values() for n in v}))

    def aviso_nova(self):
        n = self.nova
        return n and dict(versao=n["versao"], itens=n["itens"], mb=round(n["tamanho"] / 2 ** 20), sozinho=atualizar.instalado() and bool(n["sha"]))

    def novidades(self):
        return None if self.cfg["visto"] == VERSAO else dict(versao=VERSAO, itens=atualizar.NOVIDADES)

    async def vigiar_versao(self):
        """Pergunta ao GitHub ao abrir, a cada 6 horas e quando a janela abre de novo. Sem internet, nao diz nada."""
        while True:
            self.perguntou = time.monotonic()
            self.abriu.clear()
            try:
                self.nova = await asyncio.to_thread(atualizar.consultar)
                if self.nova:
                    await self.mandar(self.estado())
            except Exception:
                pass
            try:
                await asyncio.wait_for(self.abriu.wait(), 6 * 3600)
            except asyncio.TimeoutError:
                pass

    async def novidades_vistas(self, req):
        self.cfg["visto"] = VERSAO
        self.salvar_cfg()
        return web.json_response({})

    async def atualizar(self, req):
        if self.sessao:
            return erro("Termine a música antes de atualizar.")
        if not self.nova or self.baixando:
            return web.json_response({})
        self.baixando, laco, ultimo = True, asyncio.get_running_loop(), [0.0]

        def avisar(p):
            if p - ultimo[0] >= 0.01 or p == 1:
                ultimo[0] = p
                laco.call_soon_threadsafe(lambda: asyncio.ensure_future(self.mandar(dict(k="atualiza", p=round(p, 2)))))
        try:
            arq = await asyncio.to_thread(atualizar.baixar, self.nova, avisar)
            atualizar.instalar(arq)
        except RuntimeError as e:
            return erro(str(e))
        except OSError as e:
            self.anotar(f"atualizacao falhou: {e}")
            return erro("Não consegui baixar a atualização. Confira a internet e tente de novo.")
        finally:
            self.baixando = False
        return web.json_response({})

    def ranking(self, i):
        return sorted(self.notas.get(i, []), key=lambda n: (-n["pts"], n["quando"]))

    async def mandar(self, obj):
        for w in list(self.ws):
            try:
                await w.send_json(obj)
            except (ConnectionError, RuntimeError):
                self.ws.discard(w)

    # --- importacao em segundo plano, uma musica por vez, na ordem da fila
    def pronta(self, i):
        """Ja da para cantar (completa ou na versao rapida)."""
        return (self.musicas / i / "info.json").exists()

    def na_fila(self):
        """A fila como aparece na tela."""
        for i, a in self.andamento.items():
            a["pausada"], a["fazendo"], a["refaz"] = i in self.pausadas, i == self.fazendo, self.pronta(i)
        return [self.andamento[i] for i in self.ordem if i in self.andamento]

    def proxima(self):
        return next((i for i in self.ordem if i in self.andamento and i not in self.pausadas
                     and not self.andamento[i].get("erro")), None)

    def arrumar(self):
        """A fila mudou: guarda, e se a primeira agora e outra, a que estava sendo feita espera a vez dela."""
        self.ordem = [i for i in self.ordem if i in self.andamento]
        self.pausadas &= set(self.ordem)
        self.gravar("fila.json", dict(ordem=self.ordem, pausadas=sorted(self.pausadas)))
        if self.processo and self.fazendo != self.proxima():
            self.trocar = True
            try:
                self.processo.kill()        # o que ja foi feito esta salvo na pasta da musica
            except ProcessLookupError:
                pass
        self.mexeu.set()

    def video_de(self, i):
        """O video do YouTube de onde veio a musica, para a pesquisa saber o que ja esta aqui."""
        for nome in ("info.json", "pedido.json"):
            try:
                return (json.loads((self.musicas / i / nome).read_text(encoding="utf-8")).get("url") or "")[-11:]
            except OSError:
                pass
        return ""

    def por_na_fila(self, i, titulo):
        """Quem ja da para cantar na versao rapida fica pronta de vez antes das musicas novas. Melhorar o que veio de uma
        versao antiga do Desafina espera por todas."""
        self.andamento[i] = dict(id=i, titulo=titulo, passo=0, p=0, v=self.video_de(i))
        if i not in self.ordem:
            k = next((k for k, x in enumerate(self.ordem) if self.pressa(x) > self.pressa(i)), len(self.ordem))
            self.ordem.insert(k, i)

    def pressa(self, i):
        """0: falta so melhorar a versao rapida. 1: musica nova. 2: pronta, de uma versao antiga."""
        if not self.pronta(i):
            return 1
        try:
            return 0 if json.loads((self.musicas / i / "info.json").read_text(encoding="utf-8")).get("previa") else 2
        except (OSError, ValueError):
            return 2

    async def trabalhar(self):
        while True:
            self.mexeu.clear()
            i = self.proxima()
            if i is None:
                await self.mexeu.wait()
                continue
            a, p, refaz = self.andamento[i], self.musicas / i, self.pronta(i)
            extra = {"creationflags": subprocess.IDLE_PRIORITY_CLASS | ESCONDIDO} if os.name == "nt" else {}
            amb = {**os.environ, "PYTHONIOENCODING": "utf-8", "DESAFINA_CANTANDO": str(self.cantando)}
            if self.sem_placa:
                amb["DESAFINA_SEM_PLACA"] = "1"
            registro = open(self.dados / "importacao.log", "ab")
            try:
                self.fazendo, self.trocar = i, False
                await self.mandar(self.estado())
                self.processo = await asyncio.create_subprocess_exec(
                    PYTHON, "-m", "desafina.importar", str(p), str(self.modelos), cwd=str(Path(__file__).parents[1]),
                    stdout=asyncio.subprocess.PIPE, stderr=registro, env=amb, **extra)
                if self.fazendo != self.proxima():      # mudou enquanto abria
                    self.arrumar()
                async for ln in self.processo.stdout:
                    try:
                        o = json.loads(ln)
                    except ValueError:
                        continue
                    if (o.get("passo", 9), o.get("p", 1)) < (a["passo"], a["p"]):
                        continue            # voltou de onde parou: a barra nao anda para tras
                    a.update(o)
                    if i in self.andamento:
                        await self.mandar(dict(k="importando", **a))
                codigo = await self.processo.wait()
            except OSError as e:
                codigo, a["erro"] = 1, f"Não consegui iniciar a importação: {e}"
            finally:
                self.processo = self.fazendo = None
                registro.close()
            if i not in self.andamento:         # cancelada ou apagada
                if not self.pronta(i):
                    shutil.rmtree(p, ignore_errors=True)
            elif codigo == 0 and self.pronta(i):
                previa = json.loads((p / "info.json").read_text(encoding="utf-8")).get("previa")
                self.andamento.pop(i)
                self.ordem.remove(i)
                if previa:                      # ja da para cantar: o capricho vem em seguida, antes das musicas novas
                    self.por_na_fila(i, a["titulo"])
                self.arrumar()
                await self.mandar(self.estado())
                if not refaz:
                    await self.mandar(dict(k="pronta", id=i))
                continue
            elif self.trocar:                   # so perdeu a vez
                pass
            elif not a.get("erro") and not self.sem_placa and os.name == "nt":
                self.sem_placa = True           # pode ter sido a placa de video: tenta de novo sem ela, de onde parou
                self.anotar(f"importacao de {i} parou com codigo {codigo}: tentando sem a placa de video")
            elif refaz:                         # a musica continua como estava
                self.andamento.pop(i)
            else:
                shutil.rmtree(p, ignore_errors=True)
                a.setdefault("erro", "Algo deu errado ao preparar essa música. O motivo está em dados/importacao.log.")
            self.arrumar()
            await self.mandar(self.estado())

    def retomar(self):
        """Ao abrir: volta a fila de onde parou, e melhora as musicas de versoes antigas, sem baixar de novo."""
        novas, prontas = [], []
        for p in self.musicas.iterdir():
            if (p / "info.json").exists():
                info = json.loads((p / "info.json").read_text(encoding="utf-8"))
                if info.get("versao", 1) < importar.VERSAO or info.get("previa"):
                    prontas.append((info["criada"], p.name, info["nome"]))
            elif (p / "pedido.json").exists():
                ped = json.loads((p / "pedido.json").read_text(encoding="utf-8"))
                feito = json.loads((p / "baixada.json").read_text(encoding="utf-8")) if (p / "baixada.json").exists() else {}
                novas.append((ped["criada"], p.name, feito.get("titulo") and Path(feito["titulo"]).stem if ped.get("arquivo") else feito.get("titulo") or (ped.get("url") or "").removeprefix("https://www.")))
            else:
                shutil.rmtree(p, ignore_errors=True)
        for _, i, titulo in sorted(novas + prontas):        # por_na_fila poe cada uma no lugar certo
            self.por_na_fila(i, titulo)
        self.arrumar()

    async def mexer_fila(self, req):
        """Muda a ordem, pausa ou continua uma musica da fila."""
        d = await req.json()
        if d.get("ordem"):
            nova = [i for i in d["ordem"] if i in self.andamento]
            self.ordem = nova + [i for i in self.ordem if i not in nova]
        if d.get("pausar") in self.andamento:
            self.pausadas.add(d["pausar"])
        self.pausadas.discard(d.get("seguir"))
        self.arrumar()
        await self.mandar(self.estado())
        return web.json_response({})

    async def tirar_da_fila(self, i):
        """Para o que estiver sendo feito com esta musica e espera ela ficar livre."""
        self.andamento.pop(i, None)
        self.arrumar()
        for _ in range(50):
            if self.fazendo != i:
                return
            await asyncio.sleep(0.1)

    async def musica_nova(self, titulo, envio=None, **pedido):
        i = secrets.token_hex(6)
        p = self.musicas / i
        p.mkdir()
        if envio:
            os.replace(envio, p / pedido["arquivo"])
        pedido["criada"] = time.time()
        importar.gravar(p / "pedido.json", pedido)
        self.por_na_fila(i, titulo)
        self.arrumar()
        await self.mandar(self.estado())
        return web.json_response(dict(id=i))

    async def importar(self, req):
        d = await req.json()
        url = video_do_youtube(d.get("url"))
        if not url:
            return erro("Esse não parece um link de vídeo do YouTube.")
        for m in self.musicas.glob("*/info.json"):
            if json.loads(m.read_text(encoding="utf-8")).get("url") == url:
                return web.json_response(dict(id=m.parent.name, ja=True))
        for i, a in self.andamento.items():
            if a["v"] == url[-11:] and not a.get("erro"):
                return web.json_response(dict(id=i))        # ja esta na fila
        return await self.musica_nova(" ".join(str(d.get("titulo") or "").split())[:200] or url.removeprefix("https://www."), url=url)

    async def buscar(self, req):
        d = await req.json()
        q = " ".join(str(d.get("q") or "").split())[:120]
        if not q:
            return erro("Escreva o nome da música.")
        if not d.get("mais") or not self.pesquisa or self.pesquisa.texto != q:
            self.pesquisa = importar.Pesquisa(q)
        pesquisa = self.pesquisa
        try:
            lista = await asyncio.wait_for(asyncio.to_thread(pesquisa.mais), 30)
        except Exception as e:
            self.anotar(f"busca falhou: {str(e)[:300]}")
            return erro("Não consegui pesquisar no YouTube agora. Confira a internet, ou cole o link do vídeo.")
        if not d.get("mais") and lista:
            self.pesquisas = [q, *(x for x in self.pesquisas if x.casefold() != q.casefold())][:40]
            self.gravar("pesquisas.json", self.pesquisas)
        return web.json_response(dict(lista=lista, fim=pesquisa.acabou, historico=self.pesquisas))

    async def historico(self, req):
        """As pesquisas ja feitas. No POST, apaga uma ou todas."""
        if req.method == "POST":
            q = (await req.json()).get("apagar")
            self.pesquisas = [x for x in self.pesquisas if q and x != q]
            self.gravar("pesquisas.json", self.pesquisas)
        return web.json_response(self.pesquisas)

    async def arquivo(self, req):
        parte = await (await req.multipart()).next()
        nome = Path(unquote(parte.filename or "")).name if parte else ""
        ext = Path(nome).suffix.lower()
        if ext not in AUDIO:
            return erro("Use um arquivo de música, como MP3, M4A ou WAV.")
        tmp = self.dados / f"envio-{secrets.token_hex(4)}{ext}"
        with open(tmp, "wb") as f:
            while pedaco := await parte.read_chunk(1 << 18):
                f.write(pedaco)
        return await self.musica_nova(Path(nome).stem, envio=tmp, arquivo="original" + ext, nome_arquivo=nome)

    def _pacote(self, etapa):
        """Avisa a tela de quanto falta, no maximo 5 vezes por segundo, e para se a pessoa cancelar."""
        laco, quando = asyncio.get_running_loop(), [0.0]
        self.pacote_parou = False

        def andar(feito, total):
            if self.pacote_parou:
                raise pacote.Parou
            if time.monotonic() - quando[0] > 0.2 or feito >= total:
                quando[0] = time.monotonic()
                laco.call_soon_threadsafe(lambda: asyncio.ensure_future(self.mandar(dict(k="pacote", etapa=etapa, p=feito / max(1, total), mb=round(total / 2 ** 20)))))
        return andar

    async def parar_pacote(self, _):
        self.pacote_parou = True
        return web.json_response({})

    async def exportar(self, req):
        """Todas as musicas prontas num arquivo so, na pasta Downloads. As que ainda sao rascunho ficam de fora."""
        d = await req.json()
        if self.tocando:
            return erro("Termine a música antes de exportar.")
        if getattr(self, "pacote_ocupado", False):
            return erro("Já tem uma exportação ou importação andando.")
        ids = [m["id"] for m in self.estado()["musicas"] if (self.musicas / m["id"] / "voz.flac").exists() and m["id"] != self.fazendo]
        if not ids:
            return erro("Ainda não tem música pronta pra exportar.")
        self.pacote_ocupado = True
        try:
            saida = await asyncio.to_thread(pacote.exportar, self.musicas, ids, self.notas if d.get("notas", True) else {}, self.vezes if d.get("notas", True) else {},
                                            self.versao, pacote.downloads(), self._pacote("exportar"))
        except pacote.Parou:
            return web.json_response(dict(parou=True))
        except OSError as e:
            return erro(str(e) if "Falta" in str(e) else f"Não consegui gravar o arquivo: {e}")
        finally:
            self.pacote_ocupado = False
        if os.name == "nt" and not os.environ.get("DESAFINA_SEM_JANELA"):
            subprocess.Popen(f'explorer /select,"{saida}"')
        return web.json_response(dict(arquivo=saida.name, pasta=saida.parent.name, musicas=len(ids), mb=round(saida.stat().st_size / 2 ** 20)))

    async def trazer(self, req):
        """Recebe um arquivo exportado em outro PC e poe aqui as musicas que faltam."""
        if self.tocando:
            return erro("Termine a música antes de importar.")
        if getattr(self, "pacote_ocupado", False):
            return erro("Já tem uma exportação ou importação andando.")
        self.pacote_ocupado = True
        tmp = self.dados / f"pacote-{secrets.token_hex(4)}.tmp"
        try:
            if shutil.disk_usage(self.dados).free < 2 * (req.content_length or 0) + 200 * 2 ** 20:
                return erro("Falta espaço no PC pra importar esse arquivo.")
            with open(tmp, "wb") as f:
                async for pedaco in req.content.iter_chunked(1 << 20):
                    await asyncio.to_thread(f.write, pedaco)
            novas, mesmas, notas, vezes = await asyncio.to_thread(pacote.importar, tmp, self.musicas, self._pacote("importar"))
        except pacote.Parou:
            return web.json_response(dict(parou=True))
        except (ValueError, OSError) as e:
            return erro(str(e))
        finally:
            tmp.unlink(missing_ok=True)
            self.pacote_ocupado = False
            await self.mandar(self.estado())      # parou no meio: o que ja chegou inteiro aparece
        for i, l in notas.items():
            melhor = {n["nome"].lower(): n for n in self.notas.get(i, [])}     # cada pessoa tem so a melhor nota
            for n in l:
                if n["pts"] > melhor.get(n["nome"].lower(), dict(pts=-1))["pts"]:
                    melhor[n["nome"].lower()] = n
            if melhor:
                self.notas[i] = list(melhor.values())
        for i, v in vezes.items():
            self.vezes[i] = max(self.vezes.get(i, 0), v)
        self.gravar("pontuacoes.json", self.notas)
        self.gravar("vezes.json", self.vezes)
        for i in novas:                         # veio de um Desafina mais antigo: melhora aqui, sem baixar de novo
            info = json.loads((self.musicas / i / "info.json").read_text(encoding="utf-8"))
            if info.get("versao", 1) < importar.VERSAO or info.get("previa"):
                self.por_na_fila(i, info["nome"])
        self.arrumar()
        await self.mandar(self.estado())
        return web.json_response(dict(novas=len(novas), mesmas=len(mesmas)))

    async def cancelar(self, req):
        i = (await req.json()).get("id")
        if i in self.andamento:
            await self.tirar_da_fila(i)
            if not self.pronta(i):
                shutil.rmtree(self.musicas / i, ignore_errors=True)
        await self.mandar(self.estado())
        return web.json_response({})

    async def apagar(self, req):
        i = (await req.json()).get("id")
        p = self.pasta(i)
        if self.tocando == i:
            return erro("Essa música está tocando.")
        if i in self.andamento:
            await self.tirar_da_fila(i)
        shutil.rmtree(p)
        self.notas.pop(i, None)
        self.vezes.pop(i, None)
        self.gravar("vezes.json", self.vezes)
        self.gravar("pontuacoes.json", self.notas)
        await self.mandar(self.estado())
        return web.json_response({})

    async def editar(self, req):
        """Troca nome e artista na hora. So mexe na letra se a pessoa colou uma, ou pediu para procurar de novo."""
        d = await req.json()
        i = d.get("id")
        p = self.pasta(i)
        colada = str(d.get("letra") or "").strip()[:20000] or None
        info = json.loads((p / "info.json").read_text(encoding="utf-8"))
        nome, artista = str(d.get("nome") or "").strip()[:120] or info["nome"], str(d.get("artista") or "").strip()[:120]
        info["nome"], info["artista"], info["nome_visto"] = nome, artista, True
        if d.get("conferida"):
            info["rascunho"], info["colada"] = False, True
        importar.gravar(p / "info.json", info)
        quanto = 1.0
        if colada or d.get("buscar"):
            motivo = None
            if self.tocando == i or self.fazendo == i:
                motivo = "O nome foi salvo, mas a letra está em uso agora. Pause a música na lista Preparando, ou espere um pouco."
            elif not (p / "analise.npz").exists():
                motivo = "O nome foi salvo, mas essa música é de uma versão antiga. Pra trocar a letra, apague e importe de novo."
            if motivo:
                await self.mandar(self.estado())
                return erro(motivo)
            busca = dict(info)
            quanto = await asyncio.to_thread(importar.fazer_letra, p, busca, colada, info["tem_letra"] and not info.get("rascunho"))
            if colada and quanto >= 0.3:
                busca["colada"] = True
            busca["nome"], busca["artista"] = nome, artista      # vale o que a pessoa escreveu
            importar.gravar(p / "info.json", busca)
            info = busca
        await self.mandar(self.estado())
        return web.json_response(dict(tem_letra=info["tem_letra"] and not (colada and quanto < 0.3), encaixe=quanto, rascunho=info.get("rascunho", False)))

    async def conferir_nomes(self):
        """Uma vez por musica: se o nome e o artista entraram trocados, destroca. O que a pessoa escreveu nao muda."""
        await asyncio.sleep(20)
        for arq in sorted(self.musicas.glob("*/info.json")):
            try:
                info = json.loads(arq.read_text(encoding="utf-8"))
                if info.get("nome_visto") or arq.parent.name in self.andamento or self.tocando:
                    continue
                virou = bool(info.get("artista")) and await asyncio.to_thread(conferir_troca, info["nome"], info["artista"])
                agora = json.loads(arq.read_text(encoding="utf-8"))      # pode ter mudado enquanto perguntava
                if agora.get("nome_visto") or (agora["nome"], agora["artista"]) != (info["nome"], info["artista"]):
                    continue
                if virou:
                    agora["nome"], agora["artista"] = info["artista"], info["nome"]
                agora["nome_visto"] = True
                importar.gravar(arq, agora)
                if virou:
                    await self.mandar(self.estado())
            except (URLError, TimeoutError):      # sem internet: fica para a proxima vez
                return
            except (OSError, ValueError, KeyError):      # a musica saiu da lista
                continue
            await asyncio.sleep(1)

    async def musica(self, req):
        p = self.pasta(req.match_info["id"])
        mel = json.loads((p / "melodia.json").read_text(encoding="utf-8"))
        info = json.loads((p / "info.json").read_text(encoding="utf-8"))
        return web.json_response(dict(info, id=p.name, notas=mel["notas"], capa=(p / "capa").exists(),
                                      letra=json.loads((p / "letra.json").read_text(encoding="utf-8")),
                                      ranking=self.ranking(p.name)))

    async def letras(self, req):
        """Os versos de todas as musicas, para procurar por um pedaco da letra."""
        def ver():
            saida = {}
            for arq in self.musicas.glob("*/letra.json"):
                if (arq.parent / "info.json").exists():
                    saida[arq.parent.name] = [v["texto"] for v in json.loads(arq.read_text(encoding="utf-8"))["versos"] if v["texto"] != "♪"]
            return saida
        return web.json_response(await asyncio.to_thread(ver))

    async def capa(self, req):
        c = self.pasta(req.match_info["id"]) / "capa"
        if not c.exists():
            raise web.HTTPNotFound()
        b = c.read_bytes()
        tipo = ("image/webp" if b[8:12] == b"WEBP" else "image/png" if b[:4] == b"\x89PNG" else "image/jpeg")
        return web.Response(body=b, content_type=tipo)

    async def ajuste_letra(self, req):
        d = await req.json()
        p = self.pasta(d.get("id")) / "letra.json"
        let = json.loads(p.read_text(encoding="utf-8"))
        let["ajuste"] = round(max(-30, min(30, float(d["ajuste"]))), 2)
        importar.gravar(p, let)
        return web.json_response(dict(ajuste=let["ajuste"]))

    # --- cantar
    async def cantar(self, req):
        d = await req.json()
        i = d.get("id")
        p = self.pasta(i)
        if self.ajustando:
            return erro("Espere o ajuste do som terminar.")
        nomes = list(dict.fromkeys(str(x) for x in d.get("mics") or []))[:placa.CABEM]
        mics = [self.mic_de(x) for x in nomes] if nomes else [
            dict(entrada=self.cfg["entrada"], modo=self.cfg["modo"], ganho=self.cfg["ganho_mic"])]
        quais = nomes or [self.nome_principal()]
        mudou = [self.automatico(x) for x in quais]
        for m, x in zip(mics, quais):
            m["vol"] = self.vol_de(x)
        self.acertados, self.avisou = set(), {}
        if any(mudou):
            await self.mandar(self.estado())
        batalha = [int(x) for x in d.get("batalha") or []][:6]
        if any(not 0 <= x < len(mics) for x in batalha):
            return erro("Não consegui dividir os microfones da batalha. Volte e tente de novo.")
        async with self.trava:
            await self.calar()
            await self.fechar_sessao()
            laco = asyncio.get_running_loop()

            def avisar(o):
                laco.call_soon_threadsafe(self.do_motor, i, o)

            def abrir():
                return motor.Sessao(p, mics, self.cfg["saida"], self.cfg["volumes"], avisar, self.anotar, self.pc, self.folga_de(len(mics)),
                                     batalha=batalha)
            self.ultima = None
            self.cfg["volumes"]["guia"] = 0.0
            try:
                self.sessao = await no_som(abrir)
            except audio.ErroDeSom as e:
                return erro(str(e))
            self.quem_batalha, self.vez_dita = [str(x)[:24] for x in d.get("gente") or []][:6], {}
            self.tocando, self.quais = i, [" ".join(x.split()) for x in quais]
            self.medidas_antes = self.medidas
            if self.celulares:          # comecou: todo celular larga o mouse e volta a ser microfone
                self.pedir_hub(dict(k="recado", o=dict(k="canta")))
            self.cantando.touch()
            self.vezes[i] = self.vezes.get(i, 0) + 1
            self.gravar("vezes.json", self.vezes)
            return web.json_response(dict(modo=self.sessao.modo["modo"], volta=round(self.sessao.volta * 1000, 1),
                                          medido=self.sessao.medido,
                                          escala=[[a * PASSO, b * PASSO, q] for a, b, q in self.sessao.escala]))

    def chave_ensaio(self, nomes):
        """O teste vale para estes microfones, com esta caixa."""
        return "|".join(sorted(" ".join(n.split()) for n in nomes)) + "@" + " ".join((self.cfg["saida"] or "").split())

    async def ensaiar(self, req):
        """Antes da musica: toca um trecho com tudo ligado, ve se o computador da conta e ate que volume cada microfone vai."""
        d = await req.json()
        if self.ajustando or self.sessao:
            return erro("O som está em uso. Espere terminar.")
        p = self.pasta(d.get("id"))
        nomes = [str(x) for x in d.get("mics") or []][:placa.CABEM] or [self.nome_principal()]
        mics, laco = [self.mic_de(x) for x in nomes], asyncio.get_running_loop()
        self.ajustando = True

        def mostrar(q):
            laco.call_soon_threadsafe(lambda: asyncio.ensure_future(self.mandar(dict(k="ensaio", p=q))))

        def fazer():
            f, testes, outra = self.folga_de(len(mics)), 0, True
            while True:
                r = ensaio.testar(p, mics, self.cfg["saida"], self.cfg["volumes"], self.pc, f, lambda q: mostrar(q))
                testes += 1
                f = max(f, r["folga"])
                self.anotar(f"teste com {len(mics)} microfones, folga {f}: falhas {r['falhas']}, pior bloco {r['pior']:.0%}, volta {r['voltas']}")
                bom = r["falhas"] < 2 and r["andou"]
                if bom or not self.cfg["auto"] or f >= len(audio.FOLGAS) - 1:
                    return r, f, bom, testes
                if outra and r["falhas"] < 6:         # pode ter sido so o Windows ocupado: mais folga custa delay, entao confere antes
                    outra = False
                    continue
                f, outra = f + 1, True
        try:
            async with self.trava:
                await self.calar()
                r, f, bom, vezes = await no_som(fazer)
        except audio.ErroDeSom as e:
            return erro(str(e))
        finally:
            self.ajustando = False
        antes = self.folga_de(len(mics))
        if self.cfg["auto"] and f > antes:
            self.cfg["folga"], self.cfg["calmas"] = f, 0
        presos = []
        for n, m, v in zip(nomes, mics, r["voltas"]):
            n = " ".join(n.split())
            t = self.cfg["teto"][n] = ensaio.teto(v, m["ganho"], r["real"], n.startswith("Celular de "))
            self.automatico(n)
            if t < self.vol_de(n):              # escolhido na mao: nao mexe, so conta
                presos.append(n)
        if bom:
            k = self.chave_ensaio(nomes)
            self.cfg["ensaios"] = [x for x in self.cfg["ensaios"] if x != k][-30:] + [k]
        self.salvar_cfg()
        await self.mandar(self.estado())
        return web.json_response(dict(ok=bom, subiu=f > antes, folga=f, falhas=r["falhas"], altos=presos))

    def mic_de(self, nome):
        """O que ja se sabe de um microfone: o ajuste de delay e a calibracao."""
        if self.principal(nome):
            return dict(entrada=nome, modo=self.cfg["modo"], ganho=self.cfg["ganho_mic"])
        m = self.cfg["mics"].get(" ".join(nome.split()), {})
        return dict(entrada=nome, modo=m.get("modo"), ganho=m.get("ganho", self.ganho_celular(nome) if nome.startswith("Celular de ") else 1.0))

    def ganho_celular(self, nome):
        """Antes da primeira musica: o iPhone manda a voz bem baixa, e o Android ja manda forte."""
        i = next((c["id"] for c in self.celulares if c["mic"] == " ".join(nome.split())), None)
        nav = str(self.aparelhos.get(i) or "")
        return 8.0 if "iPhone" in nav or "iPad" in nav else 2.0 if "Android" in nav else GANHO_CELULAR

    def ajuste_de(self, nome):
        """O que ja foi feito neste microfone: delay medido (ms) e volume calibrado."""
        m = self.mic_de(nome)
        g = m["modo"] or {}
        return dict(ms=audio.tempo_na_folga(g, self.cfg["folga"]) if g.get("tempos") else g.get("ms"), calibrado=m["ganho"] != 1.0)

    def volume_auto(self, nome):
        """O volume que poe esta voz um pouco acima da musica, do jeito que ela esta agora. Ninguem mais comeca no maximo."""
        chega, celular = self.cfg["chega"].get(nome), nome.startswith("Celular de ")
        pico = min(0.95, max(0.05, chega * self.mic_de(nome)["ganho"])) if chega else 0.5 if celular else 0.45
        musica = 10 ** ((-11 + 40 * math.log10(max(0.15, self.cfg["volumes"]["musica"])) + 3) / 20)       # a musica toca a -11 dB
        return round(max(0.25, min(1.0, self.cfg["teto"].get(nome, 1.0), (musica / (4 * 0.3 * pico)) ** 0.5)), 2)

    def automatico(self, nome):
        """Acerta o volume deste microfone, se a pessoa nao escolheu um. Devolve se mudou."""
        nome = " ".join(nome.split())
        if not nome or nome in self.cfg["manuais"]:
            return False
        v, antes = self.volume_auto(nome), self.cfg["vozes"].get(nome)
        if antes is not None and abs(v - antes) < 0.02:
            return False
        self.por_volume(nome, v)
        self.contar_volume(nome)
        return True

    def contar_volume(self, nome):
        for c in self.celulares:
            if c["mic"] == nome:
                self.pedir_hub(dict(k="recado", id=c["id"], o=dict(k="vol", v=self.vol_de(nome), auto=nome not in self.cfg["manuais"])))

    def escolheu_volume(self, nome, v=None):
        """A pessoa mexeu: vale o dela, ate pedir o automatico de novo (v=None)."""
        if v is None:
            self.cfg["manuais"] = [x for x in self.cfg["manuais"] if x != nome]
            self.automatico(nome)
        else:
            if nome not in self.cfg["manuais"]:
                self.cfg["manuais"].append(nome)
            self.por_volume(nome, v)

    def ver_distancia(self, k, c):
        """Celular longe da boca chega fraco, e aumentar o volume so traria a sala junto: avisa quem esta com ele."""
        n = len(c.segundos)
        if k >= len(self.quais) or not self.quais[k].startswith("Celular de ") or n < self.avisou.get(k, 0) + 4:
            return
        ult = list(c.segundos)[-4:]
        self.avisou[k] = n
        if sum(canta for _, canta in ult) >= 2 and max(p for p, _ in ult) * self.mic_de(self.quais[k])["ganho"] < 0.16:
            self.avisou[k] = n + 14             # nao fica repetindo
            for x in self.celulares:
                if x["mic"] == self.quais[k]:
                    self.pedir_hub(dict(k="recado", id=x["id"], o=dict(k="perto")))

    def primeiro_ajuste(self):
        """Uma vez por musica, com os primeiros segundos de canto: agora se sabe quao forte cada um chega de verdade."""
        s, mudou = self.sessao, False
        if not s:
            return
        for k, c in enumerate(s.cantores):
            self.ver_distancia(k, c)
            if k in self.acertados or k >= len(self.quais):
                continue
            v = [p for p, canta in list(c.segundos) if canta]
            if len(v) >= 4:
                self.acertados.add(k)
                self.cfg["chega"][self.quais[k]] = round(sorted(v)[len(v) // 2], 4)
                if self.automatico(self.quais[k]):
                    mudou = True
                    self.anotar(f"volume automatico de {self.quais[k]}: {self.vol_de(self.quais[k]):.2f}")
        if mudou:
            asyncio.ensure_future(self.mandar(self.estado()))

    def por_volume(self, nome, v):
        """Cada microfone tem o seu volume, que muda na hora mesmo com a musica tocando."""
        self.cfg["vozes"][nome] = v
        if self.sessao and nome in self.quais:
            self.sessao.vols[self.quais.index(nome)] = v

    def contar_gente(self):
        """Avisa os celulares de quem ja esta na roda, para ninguem repetir nome, avatar ou cor."""
        lista = [dict(nome=str(p.get("nome")), av=p.get("av"), cor=p.get("cor") or "") for p in self.ler("disputa.json", {}).get("junto") or []
                 if not p.get("cel") and not re.fullmatch(r"Cantor \d+", str(p.get("nome")))]
        lista += [dict(id=c["id"], nome=c["nome"], av=c["av"], cor=c["cor"]) for c in self.celulares]
        if self.hub:
            self.pedir_hub(dict(k="gente", lista=lista))

    # --- celular como microfone (celular.py)
    async def ligar_hub(self):
        """Liga o processo que conversa com os celulares e segue ligado ate o Desafina fechar."""
        if self.hub and self.hub.returncode is None:
            self.pedir_hub(dict(k="convite"))
            return
        self.convite = None
        extra = {"creationflags": ESCONDIDO} if os.name == "nt" else {}
        with open(self.dados / "celular.log", "ab") as registro:
            self.hub = await asyncio.create_subprocess_exec(
                PYTHON, "-m", "desafina.celular", str(self.dados), cwd=str(Path(__file__).parents[1]), stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=registro, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, **extra)
        self.fio_hub = asyncio.create_task(self.ouvir_hub(self.hub))

    def pedir_hub(self, o):
        try:
            self.hub.stdin.write((json.dumps(o) + "\n").encode())
        except (OSError, RuntimeError):
            pass

    async def ouvir_hub(self, hub):
        async for ln in hub.stdout:
            try:
                o = json.loads(ln)
            except ValueError:
                continue
            if o["k"] in ("rato", "falando"):
                await self.mandar(o)
                continue
            if o["k"] == "pronto":
                if self.convite != o["convite"]:
                    await self.mandar(dict(k="convite"))      # mudou de rede: o QR da tela inicial tambem muda
                self.convite, self.wifi = o["convite"], o.get("wifi") or ""
                self.anotar(f"celular: porta {o['porta']}, enderecos {o['ips']}")
                self.contar_gente()
            elif o["k"] == "vol":
                nome = next((c["mic"] for c in self.celulares if c["id"] == o["id"]), None)
                if nome:
                    self.escolheu_volume(nome, None if o.get("auto") else o["v"])
                    if o.get("auto"):
                        self.contar_volume(nome)
                    self.salvar_cfg()
            elif o["k"] == "medidas":
                self.medidas, self.aparelhos = o["m"], o.get("a") or {}
                continue
            elif o["k"] == "celulares":
                self.mudou_celulares(o["lista"])
            await self.mandar(self.estado())
        if hub is self.hub:
            self.celulares = []
            await self.mandar(self.estado())

    def mudou_celulares(self, lista):
        antes, agora = ({c["id"]: c["mic"] for c in x} for x in (self.celulares, lista))
        for i in agora.keys() - antes.keys():
            self.anotar(f"celular entrou: {agora[i]}")
        for i in antes.keys() - agora.keys():
            self.anotar(f"celular saiu: {antes[i]}")
        for i, velho in antes.items():          # trocou de nome: a medida e o volume vao junto
            novo = agora.get(i, velho)
            if novo != velho:
                self.cfg["manuais"] = [novo if x == velho else x for x in self.cfg["manuais"]]
                for onde in (self.cfg["mics"], self.cfg["vozes"], self.cfg["chega"]):
                    if velho in onde:
                        onde[novo] = onde.pop(velho)
                if audio.nome_igual(self.cfg["entrada"], velho):
                    self.cfg["entrada"] = novo
                if velho in self.quais:
                    self.quais[self.quais.index(velho)] = novo
                self.salvar_cfg()
        self.celulares = lista
        for i in agora.keys() - antes.keys():
            self.automatico(agora[i])
            self.contar_volume(agora[i])            # o mesmo volume na tela do PC e na dele
        self.contar_gente()

    async def celular(self, req):
        """O QR para um celular entrar, ou tira um que ja entrou."""
        d = await req.json()
        if "mira" in d:            # a seta esta em cima de um campo de texto: o celular ja prepara o teclado
            self.pedir_hub(dict(k="recado", id=str(d.get("id")), o=dict(k="mira", campo=d["mira"])))
            return web.json_response({})
        if d.get("tirar"):
            self.pedir_hub(dict(k="tirar", id=str(d["tirar"])))
            return web.json_response({})
        async with self.trava_hub:
            if not (d.get("ver") and self.convite and self.hub and self.hub.returncode is None):
                await self.ligar_hub()
        for _ in range(100):
            if self.convite:
                break
            if self.hub.returncode is not None:
                return erro("Não consegui abrir a conexão com os celulares. O motivo está em dados/celular.log.")
            await asyncio.sleep(0.1)
        if not self.convite:
            return erro("A conexão com os celulares demorou demais. Tente de novo.")
        if "#1.." in self.convite:
            return erro("Este PC não está em nenhuma rede. Ligue no mesmo Wi-Fi do celular, ou no cabo do roteador.")
        import segno
        q = segno.make(self.convite, error="l", boost_error=False)       # tela nao suja nem amassa: melhor quadradinhos maiores
        return web.json_response(dict(svg=q.svg_inline(border=2, dark="#070b14", light="#ffffff", omitsize=True), url=self.convite,
                                      wifi=self.wifi))

    def nome_principal(self):
        return " ".join((self.cfg["entrada"] or (self.cfg["modo"] or {}).get("nome_entrada") or "").split())

    def vol_de(self, nome):
        """O volume deste microfone na caixa (0 a 1). Quem nunca foi mexido usa o geral."""
        geral = self.cfg["volumes"]["mic"]
        return self.cfg["vozes"].get(" ".join(nome.split()), max(0.75, geral) if nome.startswith("Celular de ") else geral)

    def ajustes(self):
        """Para o aviso da tela: o microfone principal ('' se ainda e o padrao do Windows) e todos os ja mexidos."""
        pr = self.nome_principal()
        return dict(principal=pr, vozes=self.cfg["vozes"], manuais=self.cfg["manuais"], ensaios=self.cfg["ensaios"], saida=" ".join((self.cfg["saida"] or "").split()), teto=self.cfg["teto"], celulares=self.celulares, mics={n: self.ajuste_de(n) for n in {pr, *self.cfg["mics"]}} if pr else {
            "": dict(ms=None, calibrado=self.cfg["ganho_mic"] != 1.0), **{n: self.ajuste_de(n) for n in self.cfg["mics"]}})

    def guardar_mic(self, nome, **o):
        """Guarda o ajuste (modo) ou a calibracao (ganho) de um microfone. Sem nome, o principal."""
        meu = " ".join((nome or self.nome_principal()).split())           # mudou o ajuste: o teste antigo nao vale mais
        self.cfg["ensaios"] = [x for x in self.cfg["ensaios"] if meu not in x.rsplit("@", 1)[0].split("|")]
        if nome and self.de_fato and audio.nome_igual(nome, self.de_fato) and not self.principal(nome):
            self.escolher_mic(nome)             # ajustou o que esta em uso: passa a ser o escolhido
        if o.get("ganho") == 1.0:
            o["ganho"] = 1.001                  # 1 e o valor de quem ainda nao calibrou
        m = self.mic_de(nome) if nome else None
        if m is None or (m["modo"] is self.cfg["modo"] and self.principal(nome)):
            if "modo" in o:
                self.cfg["modo"] = o["modo"]
            if "ganho" in o:
                self.cfg["ganho_mic"] = o["ganho"]
            self.lembrar_mic()
        else:
            nome = " ".join(nome.split())
            self.cfg["mics"][nome] = {**self.cfg["mics"].get(nome, {}), "modo": o.get("modo", m["modo"]), "ganho": o.get("ganho", m["ganho"])}
        self.salvar_cfg()

    def escolher_mic(self, nome):
        """Troca o microfone principal. Cada um tem o seu ajuste e a sua calibracao."""
        self.lembrar_mic()
        m = self.mic_de(nome)
        self.cfg["modo"], self.cfg["ganho_mic"], self.cfg["entrada"] = m["modo"], m["ganho"], nome

    async def vigiar_mics(self):
        """Plugou ou tirou um microfone: a tela procura de novo sozinha. Contar os aparelhos do Windows e de graca."""
        if os.name != "nt":
            return
        import ctypes
        contar = ctypes.windll.winmm.waveInGetNumDevs
        antes = contar()
        while True:
            await asyncio.sleep(2)
            agora = contar()
            if agora == antes or self.sessao or self.ajustando:     # cantando, avisa so quando acabar
                continue
            await asyncio.sleep(1.2)            # o Windows ainda esta arrumando o aparelho
            antes = contar()
            self.anotar(f"microfones do Windows: agora sao {antes}")
            await self.mandar(dict(k="aparelhos"))

    async def achar_mic(self):
        """Ao abrir sem microfone escolhido: se o padrao do Windows ja foi ajustado, e ele."""
        if self.cfg["entrada"] or self.cfg["modo"] or not self.cfg["mics"]:
            return
        try:
            nome = await no_som(lambda: self.sd.query_devices(audio.aparelhos(self.sd)["entrada_padrao"])["name"])
        except Exception:
            return
        if " ".join(nome.split()) in self.cfg["mics"]:
            self.escolher_mic(nome)
            self.salvar_cfg()
            await self.mandar(self.estado())

    def principal(self, nome):
        return audio.nome_igual(nome, self.cfg["entrada"]) or bool(
            not self.cfg["entrada"] and self.cfg["modo"] and audio.nome_igual(nome, self.cfg["modo"]["nome_entrada"]))

    def lembrar_mic(self):
        nome = self.cfg["entrada"] or (self.cfg["modo"] or {}).get("nome_entrada")
        if nome:
            self.cfg["mics"][" ".join(nome.split())] = dict(modo=self.cfg["modo"], ganho=self.cfg["ganho_mic"])

    def dizer_vez(self, t):
        """Batalha: o celular de cada um mostra se e a vez dele, e avisa um pouco antes."""
        s, gente = self.sessao, self.quem_batalha
        if not s or not s.batalha or len(gente) != len(s.batalha):
            return
        k = max((j for j, x in enumerate(s.escala) if t + 0.5 >= x[0] * PASSO), default=0)
        agora, depois = s.escala[k][2], s.escala[k + 1][2] if k + 1 < len(s.escala) else []
        perto = s.escala[k][1] * PASSO - t < 3.5
        for p, m in enumerate(s.batalha):
            c = next((c for c in self.celulares if " ".join(c["mic"].split()) == self.quais[m]), None)
            if not c:
                continue
            o = (dict(v="junto") if len(agora) == len(gente) else dict(v="sua")) if p in agora else dict(
                v="ja") if perto and p in depois else dict(v="espera", nome=gente[agora[0]])
            if self.vez_dita.get(c["id"]) != o:
                self.vez_dita[c["id"]] = o
                self.pedir_hub(dict(k="recado", id=c["id"], o=dict(o, k="vez")))

    def do_motor(self, i, o):
        if o["k"] == "t":
            self.dizer_vez(o["t"])
            self.primeiro_ajuste()
        elif getattr(self, "vez_dita", None):
            for c in self.vez_dita:
                self.pedir_hub(dict(k="recado", id=c, o=dict(k="vez", v="")))
            self.vez_dita = {}
        if o["k"] in ("fim", "erro_som"):
            self.sessao = self.tocando = None
            self.cantando.unlink(missing_ok=True)
            if o["k"] == "fim":
                self.ultima = dict(id=i, pts=o["pts"], cada=o.get("cada")) if o["quanto"] >= 0.8 else None
                self.anotar(f"cantou {i}: nota {o['pts']}, {o['quanto']:.0%} da musica. {o.get('resumo')}")
                self.anotar_celulares(o.get("costuma") or [])
                self.rever_folga(o["falhas"], o["quanto"] >= 0.5)
        asyncio.ensure_future(self.mandar(o))

    def folga_de(self, quantos):
        """Com dois microfones ou mais, o menor delay de todos nao da conta: a musica engasga centenas de vezes."""
        self.varios = quantos > 1
        return max(1, self.cfg["folga"]) if self.varios and self.cfg["auto"] else self.cfg["folga"]

    def rever_folga(self, falhas, inteira=False):
        """No automatico: comeca no menor delay. Se o som engasgou, a proxima musica ganha um pouco de folga.

        Um engasgo pode ter sido so o Windows ocupado naquela hora: depois de algumas musicas sem falha, tenta o menor delay de
        novo. Se engasgar outra vez, espera o dobro para tentar."""
        varios = getattr(self, "varios", False)
        if self.cfg["auto"] and (self.cfg["folga"] in (1, 2) or varios and self.cfg["folga"] == 0) and falhas > 10:
            self.cfg["folga"], self.cfg["calmas"], self.cfg["paciencia"] = 3 if falhas > 60 else max(2, self.cfg["folga"] + 1), 0, min(64, self.cfg["paciencia"] * 2)
            self.anotar(f"o som falhou {falhas} vezes: a proxima musica vai com a folga maior")
            self.salvar_cfg()
            return
        if self.cfg["auto"] and self.cfg["folga"] >= (2 if varios else 1):
            if falhas > 2:
                self.cfg["calmas"] = 0
            elif inteira:
                self.cfg["calmas"] += 1
                if self.cfg["calmas"] >= self.cfg["paciencia"]:
                    self.cfg["folga"], self.cfg["calmas"] = self.cfg["folga"] - 1, 0
                    self.anotar("som sem falhas faz tempo: a proxima musica tenta um delay menor")
            self.salvar_cfg()
        if self.cfg["auto"] and self.cfg["folga"] == 0 and falhas > 3 and not varios:
            self.cfg["folga"], self.cfg["calmas"], self.cfg["paciencia"] = 1, 0, min(64, self.cfg["paciencia"] * 2)
            self.salvar_cfg()
            self.anotar(f"o som falhou {falhas} vezes no menor delay: a proxima musica vai com mais folga")

    def anotar_celulares(self, costuma):
        """Ao fim da musica: o que chegou de cada celular, e o volume dele acertado para a proxima. Nunca no meio de uma."""
        for nome, x in zip(self.quais, costuma):
            if nome and x and x > 0.005:
                self.cfg["chega"][nome] = round(x, 4)
        for c in self.celulares:
            if c["mic"] in self.quais:
                k, g = self.quais.index(c["mic"]), self.mic_de(c["mic"])["ganho"]
                x = costuma[k] if k < len(costuma) else None
                # quem escolheu o volume na mao fica com ele: mexer aqui baixaria a voz da proxima musica
                if x and x > 0.01 and c["mic"] not in self.cfg["manuais"] and not self.cfg["mics"].get(c["mic"], {}).get("fixo"):
                    novo = max(1.5, min(10.0, 0.5 / x))
                    if self.cfg["mics"].get(c["mic"], {}).get("ganho"):       # uma musica cantada de longe nao pode dar um salto
                        novo = max(g / 1.5, min(g * 1.5, novo))
                    novo = round(float(novo), 2)
                    self.guardar_mic(c["mic"], ganho=novo)
                    self.anotar(f"{c['mic']}: costuma chegar em {x:.3f}, ganho de {g} para {novo}")
                m, a = self.medidas.get(c["id"], [0, 0, 0]), self.medidas_antes.get(c["id"], [0, 0, 0])
                self.anotar(f"{c['mic']}: chegaram {m[0] - a[0]} pacotes, foram para o som {m[1] - a[1]}, pico {m[2]}, aparelho {self.aparelhos.get(c['id'])}")

    async def fechar_sessao(self):
        s, self.sessao, self.tocando = self.sessao, None, None
        self.cantando.unlink(missing_ok=True)
        if s:
            falhas = s.falhas if s.painel is not None else 0
            await no_som(s.fechar)
            self.anotar(f"parou no meio: {s.resumo}")
            self.anotar_celulares(s.costuma)
            self.rever_folga(falhas)

    async def parar(self, req):
        await self.fechar_sessao()
        return web.json_response({})

    async def encerrar(self, req):
        """Para antes do fim e mostra a nota do que foi cantado."""
        if self.sessao:
            self.sessao.pausado = False
            self.sessao.encerrar = True
        return web.json_response({})

    async def pausa(self, req):
        if self.sessao:
            self.sessao.pausado = bool((await req.json()).get("pausado"))
        return web.json_response({})

    async def salvar(self, req):
        """Guarda a nota com o nome (ou nomes, na disputa). Nome repetido atualiza a nota, se a nova for maior."""
        d = await req.json()

        def limpos(lista):
            return [n for n in (" ".join(str(n or "").split())[:24] for n in lista[:30]) if n]
        nomes = limpos(d.get("nomes") or [d.get("nome")])
        grupos = [limpos(g) for g in (d.get("grupos") or [])[:placa.CABEM]]      # um por microfone, cada um com a sua nota
        if grupos:
            nomes = [n for g in grupos for n in g]
        if not nomes:
            return erro("Escreva o nome pra salvar.")
        if not self.ultima:
            return erro("Não tem pontuação pra salvar.")
        i, pts, cada = self.ultima["id"], self.ultima["pts"], self.ultima["cada"]
        valem = [(n, pts) for n in nomes]
        if grupos and cada and len(cada) == len(grupos):
            # quem mal cantou nao entra no ranking da musica
            valem = [(n, c["pts"]) for g, c in zip(grupos, cada) for n in g if c["parte"] >= 0.15]
        junto = len(nomes) > 1
        if not valem:
            return web.json_response({})
        antes = self.ranking(i)
        lista = self.notas.setdefault(i, [])
        for nome, pts in valem:
            velha = next((n for n in lista if n["nome"].casefold() == nome.casefold()), None)
            if velha is None:
                velha = dict(nome=nome, pts=-1, quando=0)
                lista.append(velha)
            anterior = velha["pts"] if velha["pts"] >= 0 else None
            if pts > velha["pts"]:
                velha.update(pts=pts, quando=time.time(), junto=junto)
        self.gravar("pontuacoes.json", self.notas)
        self.ultima = None
        await self.mandar(self.estado())
        return web.json_response(dict(nome=velha["nome"], pts=pts, anterior=anterior, antes=antes, depois=self.ranking(i)))

    async def disputa(self, req):
        """A disputa e as pessoas salvas, para continuar mesmo fechando o programa."""
        if req.method == "GET":
            return web.json_response(self.ler("disputa.json", {}))
        d = await req.json()
        if len(json.dumps(d)) > 3_000_000:
            return erro("Disputa grande demais.")
        self.gravar("disputa.json", {k: d.get(k) for k in ("disp", "dup", "turma", "salvos", "junto", "roda", "bat", "arena", "hist")})
        self.contar_gente()
        return web.json_response({})

    # --- som
    def salvar_cfg(self):
        self.gravar("config.json", self.cfg)

    async def som(self, req):
        def ver():
            if not self.sessao and not self.ajustando:
                audio.recarregar(self.sd)
            a = audio.aparelhos(self.sd)

            def nome(d):
                return self.sd.query_devices(d)["name"] if d is not None and d >= 0 else None
            return a, nome(a["entrada_padrao"]), nome(a["saida_padrao"])
        await self.calar()
        try:
            a, ent, sai = await no_som(ver)
        except audio.ErroDeSom as e:
            return erro(str(e))
        self.de_fato = None if self.cfg["entrada"] in a["entradas"] else ent
        ajustes = {" ".join(n.split()): self.ajuste_de(n) for n in a["entradas"]}
        return web.json_response(dict(entradas=a["entradas"], saidas=a["saidas"], ajustes=ajustes,
                                      entrada=self.cfg["entrada"] if self.cfg["entrada"] in a["entradas"] else ent,
                                      saida=self.cfg["saida"] if self.cfg["saida"] in a["saidas"] else sai,
                                      modo=self.cfg["modo"], folga="auto" if self.cfg["auto"] else self.cfg["folga"], ganho_mic=self.cfg["ganho_mic"]))

    async def escolher_som(self, req):
        d = await req.json()
        for k in ("entrada", "saida"):
            if d.get(k):
                if k == "entrada" and not audio.nome_igual(self.cfg[k], str(d[k])):
                    self.escolher_mic(str(d[k]))
                self.cfg[k] = str(d[k])
        if d.get("folga") in ("0", "1", "2"):
            self.cfg["folga"], self.cfg["auto"] = int(d["folga"]), False
        elif d.get("folga") == "auto":
            self.cfg["folga"], self.cfg["auto"] = 0, True
        self.pc.nome = self.cfg["saida"]
        self.salvar_cfg()
        await self.mandar(self.estado())
        return web.json_response(dict(modo=self.cfg["modo"], ganho_mic=self.cfg["ganho_mic"]))

    async def volume(self, req):
        d = await req.json()
        if "pc" in d:
            self.pc.mudar(d["pc"])
        if d.get("auto"):
            self.escolheu_volume(" ".join(str(d["auto"]).split()))
            self.salvar_cfg()
            await self.mandar(self.estado())
            return web.json_response({})
        for k in ("mic", "musica", "guia"):
            if k in d:
                v = max(0.0, min(1.0, float(d[k])))
                nome = " ".join(str(d.get("nome") or self.nome_principal()).split()) if k == "mic" else ""
                if not nome:
                    self.cfg["volumes"][k] = v
                    continue
                self.escolheu_volume(nome, v)
                self.contar_volume(nome)
        self.salvar_cfg()
        return web.json_response({})

    def anotar(self, texto):
        """Diagnostico do som, para descobrir problemas do aparelho."""
        with open(self.dados / "som.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%d/%m %H:%M:%S ") + texto + "\n")

    async def calar(self):
        e, self.escuta = self.escuta, None
        if e:
            await no_som(e.fechar)

    async def abertura(self, req):
        """O Chrome so deixa a pagina tocar som depois de um clique. Na abertura, quem toca e o Windows."""
        if os.name == "nt" and not self.sessao:
            import winsound
            if (await req.json()).get("parar"):
                winsound.PlaySound(None, 0)
                return web.json_response({})
            winsound.PlaySound(str(UI / "sons" / "abertura.wav"), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return web.json_response({})

    async def escutar(self, req):
        """Mostra na tela quem esta falando em cada microfone. Lista vazia desliga."""
        nomes = [str(x) for x in (await req.json()).get("mics") or []][:12]
        async with self.trava:
            await self.calar()
            if nomes and not self.sessao and not self.ajustando:
                ganhos = [self.mic_de(n)["ganho"] for n in nomes]
                unicos = dict(zip(nomes, ganhos))          # duas pessoas podem dividir o mesmo microfone
                self.escuta = e = await no_som(lambda: audio.Escuta(self.sd, list(unicos), list(unicos.values())))
                asyncio.ensure_future(self.mostrar_vozes(e, [list(unicos).index(n) for n in nomes]))
        return web.json_response({})

    async def mostrar_vozes(self, e, quais):
        parado = False
        while self.escuta is e:
            if not self.ws:                 # fecharam a janela
                await self.calar()
                return
            n = e.niveis()
            n = [n[k] for k in quais]
            if any(n) or not parado:
                await self.mandar(dict(k="vozes", n=n))
            parado = not any(n)
            await asyncio.sleep(0.06)

    async def calibrar(self, req):
        """A pessoa canta a parte mais forte por alguns segundos; sai um volume fixo, que nao muda durante a musica."""
        if self.ajustando or self.sessao:
            return erro("O som está em uso. Pare a música antes.")
        nome = (await req.json()).get("mic")
        self.ajustando = True
        await self.calar()
        laco = asyncio.get_running_loop()

        def mostrar(o):
            laco.call_soon_threadsafe(lambda: asyncio.ensure_future(self.mandar(dict(k="calibra", **o))))
        try:
            r = await no_som(lambda: audio.calibrar(self.sd, nome or self.cfg["entrada"], self.cfg["saida"], mostrar, self.pc.baixar_mic))
        except audio.ErroDeSom as e:
            return erro(str(e))
        finally:
            self.ajustando = False
        self.anotar(f"calibracao de {nome or 'principal'}: {r}")
        if r["ok"]:
            self.guardar_mic(nome, ganho=r["ganho"])
            for c in self.celulares:            # calibrou de proposito: daqui para a frente ninguem mexe
                if c["mic"] == nome:
                    self.cfg["mics"].setdefault(nome, {})["fixo"] = True
            await self.mandar(self.estado())
        return web.json_response(r)

    async def ajustar(self, req):
        if self.ajustando or self.sessao:
            return erro("O som está em uso. Pare a música antes.")
        nome = (await req.json()).get("mic")
        self.ajustando = True
        await self.calar()
        laco = asyncio.get_running_loop()

        def sondar(alto):
            pedido = json.dumps(dict(entrada=nome or self.cfg["entrada"], saida=self.cfg["saida"], alto=alto))
            try:
                r = subprocess.run([PYTHON, "-m", "desafina.sonda", pedido], cwd=str(Path(__file__).parents[1]), capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", timeout=40, creationflags=ESCONDIDO,
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
                return json.loads(r.stdout.strip().splitlines()[-1])
            except subprocess.TimeoutExpired:
                return dict(motivo="travou")
            except (OSError, ValueError, IndexError):
                return dict(motivo="nao abriu")

        def fazer():
            audio.prioridade_alta()
            ent, sai = audio.resolver(self.sd, nome or self.cfg["entrada"], self.cfg["saida"])
            return audio.ajustar_separado(self.sd, ent, sai, lambda p, m: laco.call_soon_threadsafe(
                lambda: asyncio.ensure_future(self.mandar(dict(k="ajuste", p=p)))), self.anotar, self.pc.fator, sondar)
        try:
            melhor = await no_som(fazer)
        except audio.ErroDeSom as e:
            return erro(str(e))
        finally:
            self.ajustando = False
        self.guardar_mic(nome, modo=melhor)
        await self.mandar(self.estado())
        return web.json_response(melhor)

    async def sair(self, req):
        self.acabou = True
        return web.json_response({})

    async def ate_sair(self):
        """Espera a hora de fechar: uma versao nova pediu, ou a janela foi fechada e nao ha musica sendo preparada."""
        sem, visto = 0, None
        while not self.acabou:
            await asyncio.sleep(0.5)
            pc = (self.pc.nivel, self.pc.mudo)
            if pc != visto:       # mexeram no volume do Windows
                visto = pc
                await self.mandar(dict(k="pc", v=pc[0], mudo=pc[1]))
            ocupado = self.ws or self.proxima() or not self.viu_janela
            sem = 0 if ocupado else sem + 1
            if sem > 40:       # 20 s sem janela
                return

    # --- pagina
    async def canal(self, req):
        w = web.WebSocketResponse(heartbeat=20)
        await w.prepare(req)
        self.ws.add(w)
        self.viu_janela = True
        if not self.nova and time.monotonic() - self.perguntou > 60:
            self.abriu.set()
        await w.send_json(self.estado())
        async for m in w:
            if m.type == WSMsgType.ERROR:
                break
        self.ws.discard(w)
        if not self.ws and self.sessao:   # fecharam a janela no meio da musica
            await asyncio.sleep(3)
            if not self.ws:
                await self.fechar_sessao()
        return w


def no_som(f):
    """Roda f na thread do som."""
    return asyncio.get_running_loop().run_in_executor(audio.FIO, f)


def erro(texto):
    return web.json_response(dict(erro=texto), status=400)


@web.middleware
async def so_daqui(req, handler):
    """Outros sites abertos no navegador nao podem mandar no Desafina."""
    casa = req.host
    if casa.split(":")[0] not in ("127.0.0.1", "localhost"):
        raise web.HTTPForbidden()
    origem = req.headers.get("Origin")
    if origem and origem != f"http://{casa}" or (req.method == "POST" and not origem):
        raise web.HTTPForbidden()
    try:
        r = await handler(req)
    except web.HTTPException:
        raise
    except Exception as e:   # mostra o motivo na tela e guarda o detalhe
        with open(req.app["app"].dados / "erros.log", "a", encoding="utf-8") as f:
            f.write(time.strftime("%d/%m %H:%M:%S ") + req.path + "\n" + traceback.format_exc() + "\n")
        return erro(f"Deu um erro aqui dentro: {e}")
    if not r.prepared:
        r.headers["Cache-Control"] = "no-store"
    return r


def criar(sd, dados, codigo=""):
    web_app = web.Application(middlewares=[so_daqui], client_max_size=300 * 2 ** 20)

    async def ciclo(_):
        app = web_app["app"] = App(sd, dados)
        app.codigo = codigo
        # numero e a hora em que esta versao foi instalada, lidos na abertura: mostra o que esta rodando de verdade
        quando = time.strftime("%d/%m %H:%M", time.localtime(int(codigo) / 1e9)) if codigo else ""
        app.versao = f"v{VERSAO} · {quando}"
        app.retomar()
        if (dados / "celular.json").exists():     # ja usou celular aqui: quem ja leu o QR volta sozinho
            await app.ligar_hub()
        asyncio.get_running_loop().run_in_executor(audio.FIO, motor.PLACA.ligar)     # deixa o som pronto para a primeira musica
        asyncio.get_running_loop().run_in_executor(None, atualizar.limpar)
        ts = [asyncio.create_task(app.trabalhar()), asyncio.create_task(app.vigiar_versao()), asyncio.create_task(app.achar_mic()), asyncio.create_task(app.vigiar_mics()), asyncio.create_task(app.conferir_nomes())]
        yield
        for t in ts:
            t.cancel()
        if app.processo:
            app.processo.kill()
        if app.hub and app.hub.returncode is None:
            app.hub.kill()
        await app.calar()
        await app.fechar_sessao()
        await no_som(motor.PLACA.desligar)
    web_app.cleanup_ctx.append(ciclo)

    def r(nome):
        async def f(req):
            return await getattr(req.app["app"], nome)(req)
        return f
    async def qual(_):
        return web.Response(text=codigo)
    web_app.router.add_get("/api/codigo", qual)
    web_app.router.add_get("/ws", r("canal"))
    web_app.router.add_get("/api/musica/{id}", r("musica"))
    web_app.router.add_get("/api/capa/{id}", r("capa"))
    web_app.router.add_get("/api/som", r("som"))
    web_app.router.add_get("/api/letras", r("letras"))
    web_app.router.add_get("/api/disputa", r("disputa"))
    web_app.router.add_get("/api/historico", r("historico"))
    for n in ("sair", "disputa", "importar", "buscar", "celular", "historico", "mexer_fila", "atualizar", "novidades_vistas", "escutar", "abertura", "exportar", "parar_pacote", "trazer", "arquivo", "cancelar", "apagar", "editar", "ajuste_letra", "cantar", "parar", "pausa", "encerrar",
              "salvar", "escolher_som", "volume", "ajustar", "calibrar", "ensaiar"):
        web_app.router.add_post("/api/" + n, r(n))
    web_app.router.add_get("/", lambda _: web.FileResponse(UI / "index.html"))
    web_app.router.add_static("/ui", UI)
    return web_app
