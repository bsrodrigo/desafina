"""Leva as musicas prontas de um PC para outro num arquivo so (.desafina, que e um zip sem compressao).

Dentro: desafina.json (o que veio, notas e quantas vezes cada uma foi cantada) e musicas/<id>/... O arquivo pode ter vindo de
qualquer lugar, entao so entram nomes conhecidos, e o que ja existe neste PC nunca e trocado.
"""
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

NOMES = ("info.json", "letra.json", "melodia.json", "instrumental.flac", "voz.flac", "capa", "analise.npz", "pedido.json")
PRECISA = {"info.json", "melodia.json", "instrumental.flac", "voz.flac"}
MB = 2 ** 20


class Parou(Exception):
    pass


def downloads():
    """A pasta Downloads de verdade, mesmo se a pessoa mudou de lugar."""
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                p = Path(os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]))
                if p.is_dir():
                    return p
        except OSError:
            pass
    p = Path.home() / "Downloads"
    return p if p.is_dir() else Path.home()


def _copiar(de, para, passo):
    while bloco := de.read(4 * MB):
        para.write(bloco)
        passo(len(bloco))


def _limpo(bruto):
    """info.json e pedido.json de fora: o link so pode ser do YouTube, e o arquivo de origem nunca sai da pasta da musica."""
    d = json.loads(bruto)
    if not isinstance(d, dict):
        raise ValueError("Esse arquivo tem uma música estragada. Exporte de novo no outro PC.")
    if d.get("url") and not re.fullmatch(r"https://(www\.|music\.|m\.)?(youtube\.com/(watch\?v=|shorts/)|youtu\.be/)[\w-]{11}", str(d["url"])):
        d["url"] = ""
    if d.get("arquivo") and not re.fullmatch(r"original\.\w{2,5}", str(d["arquivo"])):
        d["arquivo"] = ""
    return d


def exportar(musicas, ids, notas, vezes, versao, pasta, andar):
    """Escreve o pacote em pasta e devolve o caminho. andar(feito, total) pode levantar Parou."""
    lista = [(i, [a for n in NOMES if (a := musicas / i / n).is_file()]) for i in ids]
    total = sum(a.stat().st_size for _, l in lista for a in l)
    if shutil.disk_usage(pasta).free < total + 50 * MB:
        raise OSError(f"Falta espaço na pasta {pasta.name}: o arquivo precisa de {total / MB / 1024:.1f} GB.".replace(".", ",", 1))
    nome = f"Musicas do Desafina {time.strftime('%d-%m-%Y')}"
    saida = next(p for k in range(1, 999) if not (p := pasta / f"{nome}{f' {k}' if k > 1 else ''}.desafina").exists())
    tmp, feito = saida.with_suffix(".parte"), 0

    def passo(n):
        nonlocal feito
        feito += n
        andar(feito, total)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            z.writestr("desafina.json", json.dumps(dict(formato=1, versao=versao, musicas=ids, notas={i: notas[i] for i in ids if i in notas},
                                                        vezes={i: vezes[i] for i in ids if i in vezes}), ensure_ascii=False))
            for i, arqs in lista:
                for a in arqs:
                    with open(a, "rb") as de, z.open(zipfile.ZipInfo(f"musicas/{i}/{a.name}", time.localtime()[:6]), "w", force_zip64=True) as para:
                        _copiar(de, para, passo)
        tmp.replace(saida)
    finally:
        tmp.unlink(missing_ok=True)
    return saida


def importar(arquivo, musicas, andar):
    """Traz as musicas que faltam. Devolve (novas, repetidas, notas, vezes), com as notas ja no id que vale neste PC."""
    try:
        z = zipfile.ZipFile(arquivo)
        guia = json.loads(z.read("desafina.json"))
        assert guia["formato"] == 1
    except (zipfile.BadZipFile, KeyError, ValueError, AssertionError, TypeError):
        raise ValueError("Esse arquivo não é de músicas do Desafina, ou veio incompleto. Exporte de novo no outro PC.") from None
    with z:
        dentro = {}
        for x in z.infolist():
            m = re.fullmatch(r"musicas/([0-9a-f]{12})/([\w.]+)", x.filename)
            if m and m[2] in NOMES:
                dentro.setdefault(m[1], {})[m[2]] = x
        links = {}
        for p in musicas.glob("*/info.json"):
            url = json.loads(p.read_text(encoding="utf-8")).get("url")
            if url:
                links[url] = p.parent.name
        novas, mesmas, trocas = [], [], {}
        for i, arqs in dentro.items():
            if not PRECISA <= arqs.keys():
                continue
            info = _limpo(z.read(arqs["info.json"]))
            if not {"nome", "artista", "duracao", "tem_letra", "criada"} <= info.keys():
                continue
            ja = i if (musicas / i / "info.json").exists() else links.get(info.get("url") or "")
            trocas[i] = ja or i
            (mesmas if ja else novas).append(i)
        total = sum(x.file_size for i in novas for x in dentro[i].values())
        if shutil.disk_usage(musicas).free < total + 200 * MB:
            raise OSError(f"Falta espaço no PC: essas músicas precisam de {total / MB / 1024:.1f} GB.".replace(".", ",", 1))
        feito = 0

        def passo(n):
            nonlocal feito
            feito += n
            andar(feito, total)
        for i in novas:
            p = musicas / i
            shutil.rmtree(p, ignore_errors=True)
            p.mkdir(parents=True)
            try:
                # info.json por ultimo: sem ele, a musica ainda nao existe para o resto do programa
                for n in sorted(dentro[i], key=lambda n: n == "info.json"):
                    if n in ("info.json", "pedido.json"):
                        (p / n).write_text(json.dumps(_limpo(z.read(dentro[i][n])), ensure_ascii=False), encoding="utf-8")
                        passo(dentro[i][n].file_size)
                        continue
                    with z.open(dentro[i][n]) as de, open(p / n, "wb") as para:
                        _copiar(de, para, passo)
            except (zipfile.BadZipFile, EOFError):
                shutil.rmtree(p, ignore_errors=True)
                raise ValueError("O arquivo está estragado no meio. Copie de novo do outro PC. O que veio antes já ficou aqui.") from None
            except BaseException:
                shutil.rmtree(p, ignore_errors=True)
                raise
    limpa = lambda n: dict(nome=str(n["nome"])[:24], pts=max(0, min(100, int(n["pts"]))), quando=float(n["quando"]), junto=bool(n.get("junto")))
    notas = {trocas[i]: [limpa(n) for n in l if isinstance(n, dict) and {"nome", "pts", "quando"} <= n.keys()] for i, l in (guia.get("notas") or {}).items() if i in trocas}
    vezes = {trocas[i]: int(v) for i, v in (guia.get("vezes") or {}).items() if i in trocas}
    return novas, mesmas, notas, vezes
