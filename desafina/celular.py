"""Celular como microfone: um processo a parte que conversa direto com os celulares pela rede de casa.

O navegador so deixa usar o microfone em pagina segura, entao a pagina fica no site. Mas o som nao passa pela internet: o QR
leva o endereco deste PC e a chave, e o celular liga direto aqui, por WebRTC. Normalmente isso pede um servidor no meio para
apresentar os dois lados. Aqui nao: o celular monta sozinho a resposta deste lado a partir do QR, e este lado aprende quem e o
celular no primeiro pacote. Quem nao leu o QR nao tem a chave e e ignorado.

Com o programa, fala por linhas de JSON (entrada e saida). Com quem toca o som, por UDP dentro do proprio PC.
"""
import asyncio
import base64
import binascii
import datetime
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import struct
import sys
import time
from pathlib import Path

PORTA = 47470
SITE = os.environ.get("DESAFINA_SITE") or "https://desafina.vercel.app/celular/"
BISCOITO = 0x2112A442
MAXIMO = 8


# --- STUN: o aperto de mao que descobre o caminho. So a parte de responder
def _pedacos(d):
    i = 20
    while i + 4 <= len(d):
        t, n = struct.unpack_from("!HH", d, i)
        yield t, i, d[i + 4:i + 4 + n]
        i += 4 + n + (-n % 4)


def _com_tamanho(d, n):
    return d[:2] + struct.pack("!H", n) + d[4:]


def _assinar(d, chave):
    d = _com_tamanho(d, len(d) - 20 + 24)
    d += struct.pack("!HH", 8, 20) + hmac.new(chave, d, "sha1").digest()
    d = _com_tamanho(d, len(d) - 20 + 8)
    return d + struct.pack("!HHI", 0x8028, 4, binascii.crc32(d) ^ 0x5354554E)


def ler_stun(d, chave):
    """Um pedido com a nossa chave: devolve (apelido do celular, escolheu este caminho). Senao, None."""
    if len(d) < 20 or struct.unpack_from("!H", d)[0] != 1 or struct.unpack_from("!I", d, 4)[0] != BISCOITO:
        return None
    nome, usa, certo = "", False, False
    try:
        for t, i, v in _pedacos(d):
            if t == 6:
                nome = v.decode("utf-8", "replace")
            elif t == 0x25:
                usa = True
            elif t == 8:
                certo = hmac.compare_digest(hmac.new(chave, _com_tamanho(d[:i], i - 20 + 24), "sha1").digest(), v)
                break
    except struct.error:
        return None
    return (nome.partition(":")[2], usa) if certo and ":" in nome else None


def responder_stun(d, de, chave):
    ip = int.from_bytes(socket.inet_aton(de[0]), "big") ^ BISCOITO
    r = struct.pack("!HHI", 0x0101, 0, BISCOITO) + d[8:20]
    r += struct.pack("!HHBBHI", 0x20, 8, 0, 1, de[1] ^ (BISCOITO >> 16), ip)
    return _assinar(r, chave)


# --- quem somos: a mesma chave sempre, para o celular voltar sem ler o QR de novo
def identidade(dados):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    arq = dados / "celular.json"
    try:
        o = json.loads(arq.read_text(encoding="utf-8"))
        x509.load_pem_x509_certificate(o["cert"].encode())
        return o
    except (OSError, ValueError, KeyError):
        pass
    k = ec.generate_private_key(ec.SECP256R1())
    nome = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Desafina")])
    ja = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(nome).issuer_name(nome).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(ja - datetime.timedelta(days=2))
         .not_valid_after(ja + datetime.timedelta(days=3650)).sign(k, hashes.SHA256()))
    o = dict(cert=c.public_bytes(serialization.Encoding.PEM).decode(), porta=PORTA, apelido=secrets.token_hex(4),
             chave=secrets.token_hex(16), marca=base64.urlsafe_b64encode(c.fingerprint(hashes.SHA256())).decode().rstrip("="),
             privada=k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()).decode())
    arq.write_text(json.dumps(o), encoding="utf-8")
    return o


def enderecos():
    """Os enderecos deste PC na rede de casa, o principal primeiro."""
    achados = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 53))
            achados.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        achados += sorted(socket.gethostbyname_ex(socket.gethostname())[2], key=lambda x: not x.startswith("192.168."))
    except OSError:
        pass
    bons = [x for x in dict.fromkeys(achados) if ipaddress.ip_address(x).is_private and not x.startswith(("127.", "169.254."))]
    return bons[:3]


class Celular:
    """Um celular ligado: a conversa cifrada (DTLS) e, dentro dela, os canais de voz e de recados."""

    def __init__(self, casa, apelido):
        from OpenSSL import SSL
        from .canal.rtcsctptransport import RTCSctpTransport
        self.casa, self.apelido, self.para = casa, apelido, None
        self.id, self.nome, self.av, self.cor, self.taxa, self.mudo = None, "", 0, "", 48000, False
        self.visto, self.fechado, self.relogio, self.recados = time.monotonic(), False, None, None
        self.dtls = SSL.Connection(casa.contexto, None)
        self.dtls.set_accept_state()
        self.dtls.set_ciphertext_mtu(1200)
        self.pronto, self.quem_recebe = False, None
        self.state, self._role = "connecting", "server"         # o canal pergunta isto
        self.sctp = RTCSctpTransport(self)
        self.sctp.on("datachannel", self.novo_canal)
        self.chegou, self.ultima, self.buraco = 0, None, 0.0
        self.foi, self.salvos = None, 0

    # o que o canal de dados espera de quem leva os pacotes
    def _register_data_receiver(self, r):
        self.quem_recebe = r

    def _unregister_data_receiver(self, r):
        self.quem_recebe = None

    async def _send_data(self, d):
        if self.fechado or not self.pronto:
            raise ConnectionError
        self.dtls.send(d)
        self.escoar()

    def escoar(self):
        from OpenSSL import SSL
        while self.para:
            try:
                self.casa.rede.sendto(self.dtls.bio_read(1500), self.para)
            except SSL.WantReadError:
                break
            except SSL.Error:
                break

    async def receber(self, d):
        from OpenSSL import SSL
        self.visto = time.monotonic()
        try:
            self.dtls.bio_write(d)
            if not self.pronto:
                try:
                    self.dtls.do_handshake()
                    self.pronto, self.state = True, "connected"
                    self.escoar()
                    await self.sctp.start(None, 5000)
                except SSL.WantReadError:
                    self.escoar()
                    self.repetir()
                    return
            while True:
                try:
                    x = self.dtls.recv(2000)
                except SSL.WantReadError:
                    break
                if self.quem_recebe:
                    await self.quem_recebe._handle_data(x)
            self.escoar()
        except (SSL.ZeroReturnError, SSL.Error, ConnectionError):
            self.fechar()

    def repetir(self):
        """Um pacote do aperto de mao pode se perder: manda de novo na hora certa."""
        t = self.dtls.DTLSv1_get_timeout()
        if self.relogio:
            self.relogio.cancel()
        if t is not None and not self.pronto and not self.fechado:
            self.relogio = asyncio.get_running_loop().call_later(t + 0.01, self._de_novo)

    def _de_novo(self):
        if not self.pronto and not self.fechado:
            try:
                self.dtls.DTLSv1_handle_timeout()
            except Exception:
                return
            self.escoar()
            self.repetir()

    def novo_canal(self, c):
        if c.label == "voz":
            c.on("message", self.voz)
        elif c.label == "rato":            # so o movimento da seta: o que se perder no caminho nao faz falta
            c.on("message", self.recado)
        else:
            self.recados = c
            c.on("message", self.recado)

    def voz(self, d):
        if not self.id or not isinstance(d, bytes) or len(d) < 6:
            return
        self.chegou += 1
        agora = time.monotonic()
        if self.ultima:                     # o maior tempo sem chegar voz: e o que vira corte no som
            self.buraco = max(self.buraco, agora - self.ultima)
        self.ultima = agora
        for x in self.inteiros(d):
            self.casa.espalhar(self.id, x)

    def inteiros(self, d):
        """Celular novo manda em cada pacote o pedaco de agora e uma copia do anterior (primeiro bit ligado). Se o Wi-Fi
        perdeu o anterior, ele sai da copia, e nao vira buraco na voz. Devolve os pacotes simples, na ordem."""
        n = int.from_bytes(d[:4], "little")
        if n < 1 << 31:
            self.foi = n
            return [d]
        n -= 1 << 31
        meio = 4 + (len(d) - 4) // 4 * 2
        saem = [n.to_bytes(4, "little") + d[4:meio]]
        if self.foi is not None and self.foi == n - 2:
            saem.insert(0, (n - 1).to_bytes(4, "little") + d[meio:])
            self.salvos += 1
        if self.foi is not None and 0 <= self.foi - n < 500:
            return []                       # atrasado, ou ja saiu da copia
        self.foi = n
        return saem

    def recado(self, d):
        try:
            o = json.loads(d)
        except (ValueError, TypeError):
            return
        k = o.get("k")
        if k == "eco":
            self.mandar(dict(o, b=round(self.buraco * 1000), dobra=1))
            self.buraco = 0.0
        elif k == "oi":                     # ainda escolhendo o nome: quer saber quem ja esta na roda
            self.mandar(self.casa.gente)
        elif k == "sair":
            self.fechar()
        elif k == "aparelho" and self.id and isinstance(o.get("a"), dict):
            self.casa.aparelhos[self.id] = str({x: o["a"][x] for x in list(o["a"])[:10]})[:300]
        elif k == "rato" and self.id:
            self.rato(o)
        elif k == "vol" and self.id:
            self.casa.dizer(dict(k="vol", id=self.id, auto=bool(o.get("auto")), v=max(0.0, min(1.0, float(o.get("v") or 0)))))
        elif k == "ola":
            novo = self.id is None
            i = re.sub(r"\W", "", str(o.get("id") or ""))[:16]
            if not i:
                return
            self.id, self.taxa = i, int(o.get("taxa") or 48000)
            self.nome, self.av = " ".join(str(o.get("nome") or "").split())[:18] or "Cantor", int(o.get("av") or 0) % 18
            cor = str(o.get("cor") or "")
            self.cor = cor if re.fullmatch(r"#[0-9a-f]{6}", cor) else ""
            self.mudo = bool(o.get("mudo"))
            if novo:
                self.casa.chegou(self)
            self.casa.avisar()

    def rato(self, o):
        """O celular como mouse: onde a seta esta (0 a 1 da tela), um clique, ou rolar a pagina."""
        f = o.get("f")
        if f not in ("mover", "clique", "rola", "aqui", "fim", "texto", "enter"):
            return
        try:
            lim = lambda v, a: max(a, min(1.0, float(v)))
            r = dict(k="rato", id=self.id, f=f)
            if o.get("x") is not None:
                r.update(x=round(lim(o["x"], 0.0), 5), y=round(lim(o["y"], 0.0), 5))
            if f == "texto":
                r["v"] = str(o["v"])[:300]
            if f == "mover":
                r["n"] = int(o["n"])
            if f == "rola":
                r["dy"] = lim(o["dy"], -1.0)
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        self.casa.dizer(r)

    def mandar(self, o):
        if self.recados and not self.fechado and self.recados.readyState == "open":
            self.recados.send(json.dumps(o, ensure_ascii=False))

    def fechar(self):
        if self.fechado:
            return
        self.fechado, self.state = True, "closed"
        if self.relogio:
            self.relogio.cancel()
        self.casa.saiu(self)


class Casa(asyncio.DatagramProtocol):
    """A porta da rede de casa: separa os pacotes de cada celular."""

    def __init__(self, dados, dizer):
        from OpenSSL import SSL, crypto
        self.dados, self.dizer, self.eu = dados, dizer, identidade(dados)
        self.chave = self.eu["chave"].encode()
        self.contexto = SSL.Context(SSL.DTLS_METHOD)
        self.contexto.use_certificate(crypto.load_certificate(crypto.FILETYPE_PEM, self.eu["cert"].encode()))
        self.contexto.use_privatekey(crypto.load_privatekey(crypto.FILETYPE_PEM, self.eu["privada"].encode()))
        self.contexto.set_cipher_list(b"ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-ECDSA-CHACHA20-POLY1305:ECDHE-ECDSA-AES256-GCM-SHA384")
        self.contexto.set_options(SSL.OP_NO_QUERY_MTU)
        self.rede = self.dentro = None
        self.por_apelido, self.caminhos, self.lugares, self.ouvintes = {}, {}, {}, {}
        self.gente, self.aparelhos = dict(k="gente", lista=[], rato=1), {}     # rato: este PC entende o celular como mouse
        self.fala = {}
        self.filas, self.medidas = {}, {}       # medidas: pacotes que chegaram, que foram para o som, e o pico

    def connection_made(self, rede):
        self.rede = rede

    def error_received(self, e):
        pass

    def datagram_received(self, d, de):
        if not d:
            return
        if d[0] < 4:
            r = ler_stun(d, self.chave)
            if not r or not r[0]:
                return
            c = self.por_apelido.get(r[0])
            if c is None:
                if len(self.por_apelido) >= MAXIMO * 2:
                    return
                c = self.por_apelido[r[0]] = Celular(self, r[0])
            c.visto = time.monotonic()
            self.caminhos[de] = c
            if r[1] or c.para is None:
                c.para = de
            self.rede.sendto(responder_stun(d, de, self.chave), de)
        elif 20 <= d[0] < 64 and de in self.caminhos:
            c = self.caminhos[de]
            c.para = de
            # um pacote por vez e na ordem: o canal nao gosta de ser interrompido no meio
            f = self.filas.get(c)
            if f is None:
                f = self.filas[c] = asyncio.Queue(2000)
                asyncio.ensure_future(self.trabalhar(c, f))
            try:
                f.put_nowait(d)
            except asyncio.QueueFull:
                pass

    async def trabalhar(self, c, f):
        while not c.fechado:
            await c.receber(await f.get())

    # --- quem esta aqui
    def celulares(self):
        return sorted((c for c in self.por_apelido.values() if c.id), key=lambda c: self.lugares.get(c.id, 99))

    def chegou(self, c):
        for outro in list(self.por_apelido.values()):       # o mesmo celular voltou: o antigo sai
            if outro is not c and outro.id == c.id:
                outro.id = None
                outro.fechar()
        self.lugares.setdefault(c.id, next(k for k in range(1000) if k not in self.lugares.values()))

    def saiu(self, c):
        self.por_apelido = {a: x for a, x in self.por_apelido.items() if x is not c}
        self.caminhos = {a: x for a, x in self.caminhos.items() if x is not c}
        f = self.filas.pop(c, None)
        if f:
            try:
                f.put_nowait(b"")
            except asyncio.QueueFull:
                pass
        if c.id:
            self.avisar()

    def avisar(self):
        lista, usados = [], set()
        for c in self.celulares():
            nome, n = f"Celular de {c.nome}", 2
            while nome.lower() in usados:
                nome, n = f"Celular de {c.nome} {n}", n + 1
            usados.add(nome.lower())
            lista.append(dict(id=c.id, n=self.lugares[c.id], mic=nome, nome=c.nome, av=c.av, cor=c.cor, taxa=c.taxa, mudo=c.mudo))
        tmp = self.dados / "celulares.tmp"
        tmp.write_text(json.dumps(dict(porta=self.dentro.get_extra_info("sockname")[1], lista=lista)), encoding="utf-8")
        for _ in range(5):
            try:
                os.replace(tmp, self.dados / "celulares.json")
                break
            except OSError:             # alguem estava lendo
                time.sleep(0.01)
        self.dizer(dict(k="celulares", lista=lista))

    async def vigiar(self):
        vez = 0
        while True:
            await asyncio.sleep(0.5)
            vez += 1
            if vez % 4 == 0 and self.medidas:
                self.dizer(dict(k="medidas", m={i: [a, b, round(p, 3)] for i, (a, b, p) in self.medidas.items()}, a=self.aparelhos))
            agora = time.monotonic()
            for c in list(self.por_apelido.values()):
                if agora - c.visto > 8:
                    c.fechar()
            self.ouvintes = {q: t for q, t in self.ouvintes.items() if agora - t < 2}

    async def contar_fala(self):
        """Quem esta falando agora, para o avatar de cada um brilhar na tela."""
        parado = True
        while True:
            await asyncio.sleep(0.08)
            fala, self.fala = self.fala, {}
            n = {i: round(min(1.0, v ** 0.5 * 2.4), 2) for i, v in fala.items() if v > 0.006}
            if n or not parado:
                self.dizer(dict(k="falando", n=n))
            parado = not n

    # --- para quem toca o som, dentro do PC
    def espalhar(self, i, d):
        x = [v for (v,) in struct.iter_unpack("<h14x", d[4:4 + (len(d) - 4) // 16 * 16])]        # uma amostra a cada 8 basta
        if x:
            self.fala[i] = max(self.fala.get(i, 0.0), (sum(v * v for v in x) / len(x)) ** 0.5 / 32768)
        m = self.medidas.setdefault(i, [0, 0, 0.0])
        m[0] += 1
        m[2] = max(m[2], max(map(abs, struct.unpack_from("<8h", d, 4)), default=0) / 32768 if len(d) >= 20 else 0.0)
        for (quem, de) in self.ouvintes:
            if quem == i:
                m[1] += 1
                self.dentro.sendto(d, de)


class Dentro(asyncio.DatagramProtocol):
    def __init__(self, casa):
        self.casa = casa

    def connection_made(self, t):
        self.casa.dentro = t

    def datagram_received(self, d, de):
        quem = d.decode("ascii", "replace")
        if quem.startswith("-"):            # esta fechando
            self.casa.ouvintes.pop((quem[1:], de), None)
        else:
            self.casa.ouvintes[(quem, de)] = time.monotonic()

    def error_received(self, e):
        pass


def nome_do_wifi():
    """O nome da rede sem fio deste PC, para o celular saber em qual entrar. Vazio no cabo, ou se o Windows nao contar."""
    if sys.platform != "win32":
        return os.environ.get("DESAFINA_WIFI", "")
    import subprocess
    try:
        r = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, timeout=4, creationflags=0x08000000)
        achou = re.search(rb"^\s*SSID\s*:\s*(.+?)\s*$", r.stdout, re.M)
        return achou[1].decode("utf-8", "replace")[:32] if achou else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def convite(eu, porta, wifi=""):
    """O endereco que vai no QR. O que vem depois do # fica so no celular: nem o site recebe."""
    ips = "_".join("%08x" % int(ipaddress.ip_address(x)) for x in enderecos())
    return f"{SITE}#1.{ips}.{porta}.{eu['apelido']}.{eu['chave']}.{eu['marca']}" + (
        "." + base64.urlsafe_b64encode(wifi.encode()).decode().rstrip("=") if wifi else "")


async def rodar(dados):
    laco = asyncio.get_running_loop()

    def dizer(o):
        print(json.dumps(o), flush=True)
    casa = Casa(dados, dizer)
    porta = None
    for p in [casa.eu["porta"], *range(PORTA, PORTA + 10), 0]:
        try:
            t, _ = await laco.create_datagram_endpoint(lambda: casa, local_addr=("0.0.0.0", p))
            porta = t.get_extra_info("sockname")[1]
            break
        except OSError:
            continue
    await laco.create_datagram_endpoint(lambda: Dentro(casa), local_addr=("127.0.0.1", 0))
    casa.avisar()

    async def convidar():
        wifi = await asyncio.to_thread(nome_do_wifi)
        dizer(dict(k="pronto", convite=convite(casa.eu, porta, wifi), porta=porta, ips=enderecos(), wifi=wifi))
    await convidar()
    asyncio.ensure_future(casa.vigiar())
    asyncio.ensure_future(casa.contar_fala())

    def ler():
        for ln in sys.stdin:
            laco.call_soon_threadsafe(pedido, ln)
        laco.call_soon_threadsafe(fim.set)

    def pedido(ln):
        try:
            o = json.loads(ln)
        except ValueError:
            return
        if o.get("k") == "convite":
            asyncio.ensure_future(convidar())
        elif o.get("k") == "tirar":
            for c in casa.celulares():
                if c.id == o.get("id"):
                    c.mandar(dict(k="tchau"))
                    laco.call_later(0.2, c.fechar)
        elif o.get("k") == "gente":
            casa.gente = o = dict(o, rato=1)
            for c in list(casa.por_apelido.values()):
                c.mandar(o)
        elif o.get("k") == "recado":
            for c in casa.celulares():
                if o.get("id") in (None, c.id):
                    c.mandar(o["o"])
    fim = asyncio.Event()
    import threading
    threading.Thread(target=ler, daemon=True).start()
    await fim.wait()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    from . import audio
    audio.prioridade_alta()
    if sys.platform == "win32":     # o relogio do Windows anda de 15 em 15 ms se ninguem pedir melhor
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)
    # o laco padrao do Windows (Python ate 3.13.5) para de ouvir para sempre se manda um pacote a quem ja fechou a porta,
    # e aqui isso e normal: cada musica abre e fecha a sua. O laco com select nao tem esse defeito
    laco = asyncio.SelectorEventLoop()
    asyncio.set_event_loop(laco)
    laco.run_until_complete(rodar(Path(sys.argv[1])))


if __name__ == "__main__":
    main()
