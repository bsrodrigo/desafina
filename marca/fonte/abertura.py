"""Som da abertura: o D cai, canta cada letra subindo, o i desafina, volta pro tom e o coro fecha."""
import sys, wave
import numpy as np
T = 44100
rng = np.random.default_rng(3)
som = np.zeros((int(T * 4.0), 2))

def por(x, t, pan=0.0, v=1.0):
    a = int(t * T); x = x[:len(som) - a]
    som[a:a + len(x), 0] += x * v * np.cos((pan + 1) * np.pi / 4)
    som[a:a + len(x), 1] += x * v * np.sin((pan + 1) * np.pi / 4)

def voz(hz, dur, ataque=.02, solta=.12, vib=.10, formas=((780, 130, 1.), (1180, 160, .6), (2850, 260, .22), (3700, 300, .1))):
    """hz: numero ou curva. Uma voz cantando 'a': harmonicos com o peso das ressonancias da boca."""
    n = int(dur * T); t = np.arange(n) / T
    f = np.broadcast_to(hz, n) * 2 ** (vib * np.sin(2 * np.pi * 5.6 * t) * np.clip(t / .25, 0, 1) / 12)
    y = np.zeros(n)
    for desv, g in ((0, 1.), (.09, .5), (-.08, .5)):
        fase = 2 * np.pi * np.cumsum(f * 2 ** (desv / 12)) / T + rng.uniform(0, 6)
        for h in range(1, 26):
            fh = f * h
            a = sum(p * np.exp(-((fh - c) / w) ** 2 / 2) for c, w, p in formas) + .55 * np.exp(-fh / 420)
            y += g * a * np.sin(h * fase) * (fh < 9000) / h ** .25
    env = np.minimum(1, t / ataque) * np.minimum(1, (dur - t) / solta)
    return y / 3 * env

def sino(hz, dur, v=1.):
    t = np.arange(int(dur * T)) / T
    return v * sum(a * np.sin(2 * np.pi * hz * m * t) * np.exp(-t * d) for m, a, d in ((1, 1, 5), (2.76, .35, 9), (5.4, .15, 16)))

def bumbo(f0=150, f1=48, dur=.38):
    t = np.arange(int(dur * T)) / T
    return np.sin(2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-t * 28)) / T) * np.exp(-t * 9)

def palma():
    t = np.arange(int(.22 * T)) / T; r = rng.normal(0, 1, len(t)); r = np.convolve(np.diff(r, prepend=0), np.ones(4) / 4, "same")
    return r * (np.exp(-t * 26) + .8 * np.exp(-np.abs(t - .012) * 300) + .8 * np.exp(-np.abs(t - .024) * 300))

nota = lambda m: 440 * 2 ** ((m - 69) / 12)
# caindo: assobio que desce, e o baque
t = np.arange(int(.27 * T)) / T
por(np.sin(2 * np.pi * np.cumsum(1500 * np.exp(-t * 5.2)) / T) * np.minimum(1, t / .03) * (1 - t / .27), .23, 0, .10)
por(bumbo(), .50, 0, .85); por(palma(), .50, 0, .10)
# e s a f
for k, (m, q) in enumerate(zip((60, 64, 67, 72), (.80, .94, 1.08, 1.22))):
    por(voz(nota(m), .17, .012, .07), q, -.4 + .2 * k, .34); por(sino(nota(m + 12), .5), q, -.4 + .2 * k, .10); por(bumbo(110, 60, .12), q, 0, .22)
# o i entra e despenca do tom
n = int(.62 * T); u = np.linspace(0, 1, n)
por(voz(nota(76) * 2 ** (-(3.4 * np.clip((u - .18) / .82, 0, 1) ** 1.3 + .25 * np.sin(u * 40) * u) / 12), .62, .012, .12, .5), 1.36, .3, .40)
# volta num pulo
n = int(.16 * T)
por(voz(np.geomspace(nota(67), nota(76), n), .16, .02, .04, 0), 2.03, .3, .30)
por(voz(nota(79), .15, .012, .06), 2.20, .45, .32); por(sino(nota(91), .5), 2.20, .45, .09); por(bumbo(110, 60, .12), 2.20, 0, .22)
# coro
for m, p, g in ((48, 0, .30), (60, -.5, .24), (64, .5, .22), (67, -.25, .22), (72, .3, .22), (76, -.6, .15), (84, .6, .10)):
    por(voz(nota(m), 1.45, .03, .75, .16), 2.34, p, g)
por(bumbo(170, 44, .55), 2.34, 0, .95); por(palma(), 2.34, 0, .20)
for k, m in enumerate((84, 88, 91, 96, 100, 103)):
    por(sino(nota(m), .9), 2.36 + k * .055, -.6 + .24 * k, .06)
# sala curta
eco = np.zeros_like(som)
for d, g in ((.031, .20), (.053, .16), (.089, .12), (.137, .08), (.211, .05)):
    k = int(d * T); eco[k:, 0] += som[:-k, 1] * g; eco[k:, 1] += som[:-k, 0] * g
som = np.tanh((som + eco) * 1.15); som *= .82 / np.abs(som).max(); som[-int(.3 * T):] *= np.linspace(1, 0, int(.3 * T))[:, None]
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(T); w.writeframes((som * 32767).astype("<i2").tobytes())
for a in np.arange(0, 4, .2):
    x = som[int(a * T):int((a + .2) * T)].mean(1); e = np.abs(np.fft.rfft(x * np.hanning(len(x)))); print(f"{a:.1f}s rms {np.sqrt((x**2).mean()):.3f} pico em {np.argmax(e) * T / len(x):.0f} Hz")
