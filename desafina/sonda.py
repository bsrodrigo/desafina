"""Testa, num processo a parte, falar direto com o driver do microfone (WDM-KS), sem passar pelo Windows.

Alguns drivers travam ou derrubam o programa neste modo. Aqui, se isso acontecer, so este processo morre.
"""
import json
import sys


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    import sounddevice as sd

    from . import audio, som
    sd = som.embrulhar(sd)
    d = json.loads(sys.argv[1])
    audio._iniciar_com()
    audio.prioridade_alta()
    ent, sai = audio.resolver(sd, d["entrada"], d["saida"])
    base, quem = audio.base_separada(sd, ent, sai, 48000), audio.achar_direto(sd, ent)
    if quem is None:
        print(json.dumps(dict(motivo="sem driver direto")), flush=True)
        return
    motivos = []
    for taxa in dict.fromkeys([48000, int(sd.query_devices(quem)["default_samplerate"]), 44100, 16000]):
        ritmo = dict(exclusivo=True, direto=True, taxa=taxa)
        try:
            ms, volume, _, como = audio.medir_separado(sd, base, 1, [ritmo], d["alto"])
        except Exception as e:
            motivos.append(f"{taxa}: {e}")
            continue
        print(json.dumps(dict(ms=ms, ritmo=ritmo, volume=volume, como=como)), flush=True)
        return
    print(json.dumps(dict(motivo="; ".join(motivos)[:400])), flush=True)


if __name__ == "__main__":
    main()
