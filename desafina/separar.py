"""Separa a voz do instrumental com um modelo MDX-Net (UVR), na placa de video se der, ou no processador."""
import hashlib
import os
import sys
import time
import urllib.request

import numpy as np

BASE = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/"
TAXA = 44100
SALTO, DIM_T = 1024, 256
BLOCO = SALTO * (DIM_T - 1)
# da_voz: o modelo entrega a voz; senao, entrega o que sobra sem a voz principal
VOZ = dict(nome="UVR-MDX-NET-Voc_FT.onnx", n_fft=7680, dim_f=3072, ganho=1.021, da_voz=True, tamanho=66762490,
           sha="534b2070fcc7df514b13ef660dc8cbb328679c2374d04354a5c42bb14ecce111")
PRINCIPAL = dict(nome="UVR_MDXNET_KARA_2.onnx", n_fft=5120, dim_f=2048, ganho=1.065, da_voz=False, tamanho=52786726,
                 sha="bf32e15105a09c0f7dddd2b67346146334d6f3ecb399ed7638eba2ab07cbf5f4")


def baixar(url, destino, sha, tamanho, avisar=lambda p: None):
    """Baixa um arquivo grande uma vez so e confere se veio inteiro."""
    if destino.exists():
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    h, lido = hashlib.sha256(), 0
    with urllib.request.urlopen(url, timeout=60) as r, open(parcial, "wb") as f:
        while pedaco := r.read(1 << 18):
            f.write(pedaco)
            h.update(pedaco)
            lido += len(pedaco)
            avisar(min(1, lido / tamanho))
    if h.hexdigest() != sha:
        parcial.unlink()
        raise RuntimeError(f"O arquivo {destino.name} veio corrompido. Tente de novo.")
    os.replace(parcial, destino)
    return destino


def garantir_modelo(pasta, m, avisar=lambda p: None):
    return baixar(BASE + m["nome"], pasta / m["nome"], m["sha"], m["tamanho"], avisar)


def _stft(x, n_fft, janela):
    x = np.pad(x, ((0, 0), (n_fft // 2, n_fft // 2)), mode="reflect")
    q = np.lib.stride_tricks.sliding_window_view(x, n_fft, axis=1)[:, ::SALTO][:, :DIM_T]
    return np.fft.rfft(q * janela, axis=2).astype(np.complex64)


def _istft(s, n_fft, janela):
    q = np.fft.irfft(s, n_fft, axis=2).astype(np.float32) * janela
    tam = n_fft + SALTO * (DIM_T - 1)
    x, peso = np.zeros((s.shape[0], tam), np.float32), np.zeros(tam, np.float32)
    for i in range(DIM_T):
        x[:, i * SALTO:i * SALTO + n_fft] += q[:, i]
        peso[i * SALTO:i * SALTO + n_fft] += janela ** 2
    return (x / np.maximum(peso, 1e-8))[:, n_fft // 2:n_fft // 2 + BLOCO]


def _no_processador(arquivo, nucleos=None):
    import onnxruntime as ort
    op = ort.SessionOptions()
    op.intra_op_num_threads = nucleos or max(1, (os.cpu_count() or 2) // 2)
    op.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(arquivo), op, providers=["CPUExecutionProvider"])


def _na_placa(arquivo):
    """A rede na placa de video (DirectML), ou None."""
    import onnxruntime as ort
    if "DmlExecutionProvider" not in ort.get_available_providers():
        return None
    try:
        op = ort.SessionOptions()
        op.enable_mem_pattern = False
        op.log_severity_level = 3
        r = ort.InferenceSession(str(arquivo), op, providers=["DmlExecutionProvider", "CPUExecutionProvider"])
        return r if r.get_providers()[0] == "DmlExecutionProvider" else None
    except Exception as e:
        print(f"placa de video: {e}", file=sys.stderr)
        return None


class Rede:
    """Usa a placa de video quando ela existe e da o mesmo resultado; senao, o processador."""

    def __init__(self, arquivo, nucleos=None):
        self.arquivo, self.nucleos = arquivo, nucleos
        self.placa, self.cpu, self.conferida = _na_placa(arquivo), None, False

    def _cpu(self, e):
        self.cpu = self.cpu or _no_processador(self.arquivo, self.nucleos)
        return self.cpu.run(None, {self.cpu.get_inputs()[0].name: e})[0]

    def rodar(self, e):
        if self.placa:
            try:
                o = self.placa.run(None, {self.placa.get_inputs()[0].name: e})[0]
                if self.conferida:
                    if np.isfinite(o).all():
                        return o
                else:                       # a primeira conta e feita nos dois, para ter certeza
                    certo = self._cpu(e)
                    if np.isfinite(o).all() and np.abs(o - certo).max() <= 0.02 * np.abs(certo).max() + 1e-4:
                        self.conferida, self.cpu = True, None
                        return o
                print("placa de video: resultado diferente, vou no processador", file=sys.stderr)
            except Exception as erro:
                print(f"placa de video: {erro}", file=sys.stderr)
            self.placa = None
        return self._cpu(e)


def separar(mix, arquivo, m, avisar=lambda p: None, nucleos=None, guarda=None):
    """mix: (2, n) a 44100 Hz. Devolve (voz, resto) no mesmo formato.

    guarda: caminho (sem extensao) onde o que ja foi feito fica salvo. Se o programa fechar no meio, continua dali.
    """
    inicio, rede = time.monotonic(), None
    n_fft, dim_f = m["n_fft"], m["dim_f"]
    borda, util = n_fft // 2, BLOCO - n_fft
    janela = np.hanning(n_fft + 1)[:-1].astype(np.float32)
    n = mix.shape[1]
    cheio = np.pad(mix, ((0, 0), (borda, util + borda)))
    partes, feitas = range(0, n, util), 0
    if guarda:
        arq, conta = guarda.with_suffix(".npy"), guarda.with_suffix(".txt")
        try:
            sai = np.load(arq, mmap_mode="r+")
            feitas = int(conta.read_text()) if sai.shape == (2, n + util) else 0
        except (OSError, ValueError):
            sai = None
        if not feitas:
            sai = None                      # no Windows, o arquivo aberto nao pode ser trocado
            conta.unlink(missing_ok=True)
            sai = np.lib.format.open_memmap(arq, "w+", np.float32, (2, n + util))
    else:
        sai = np.zeros((2, n + util), np.float32)
    retomou = feitas
    for k, i in enumerate(partes):
        if k < feitas:
            continue
        onda = cheio[:, i:i + BLOCO]
        onda = np.pad(onda, ((0, 0), (0, BLOCO - onda.shape[1])))
        if np.abs(onda).max() > 1e-4:   # silencio nao precisa da rede
            s = _stft(onda, n_fft, janela)
            e = np.stack([s[0].real, s[0].imag, s[1].real, s[1].imag])[:, :, :dim_f].transpose(0, 2, 1)[None].copy()
            e[:, :, :3] = 0
            rede = rede or Rede(arquivo, nucleos)
            o = rede.rodar(e.astype(np.float32))[0].transpose(0, 2, 1)
            f = np.zeros_like(s)
            f[0, :, :dim_f] = o[0] + 1j * o[1]
            f[1, :, :dim_f] = o[2] + 1j * o[3]
            sai[:, i:i + util] = _istft(f, n_fft, janela)[:, borda:borda + util]
        if guarda:
            conta.write_text(str(k + 1))
        avisar((k + 1) / len(partes))
    sai = np.array(sai[:, :n]) * m["ganho"]
    print(f"separar {m['nome']}: {n / TAXA:.0f} s de musica em {time.monotonic() - inicio:.0f} s, "
          f"{'placa de video' if rede and rede.placa else 'processador'}, comecou da parte {retomou} de {len(partes)}", file=sys.stderr)
    return (sai, mix - sai) if m["da_voz"] else (mix - sai, sai)
