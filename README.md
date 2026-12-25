<h1><picture><source media="(prefers-color-scheme: dark)" srcset="marca/7-nome.svg"><img src="marca/7-nome-escuro.svg" alt="Desafina" width="420"></picture></h1>

Karaokê com nota, de graça, rodando no próprio PC com Windows. Você procura a música, ele separa a voz, acha a letra, e mostra ao vivo se você está afinado.

## Instalar

Baixe o [Desafina-Instalador.exe](https://github.com/bsrodrigo/desafina/releases/latest/download/Desafina-Instalador.exe) e abra. Não precisa de Python. O Windows pode mostrar um aviso azul, porque o instalador não tem assinatura digital: clique em **Mais informações** e **Executar assim mesmo**.

Antes de cada música, a **sala de preparação** acha o microfone de cada um e acerta volume, atraso e microfonia.

### Pelo código

Com o [Python 3.13](https://www.python.org/downloads/) instalado, clone o projeto e abra `Desafina.bat`. Para gerar o instalador, veja `instalador/montar.py`. A página fica em `site/`.

As músicas, notas e ajustes ficam na pasta `dados/`, que não vai para o GitHub.

O app avisa quando sai versão nova e atualiza com um clique.

### Publicar uma versão

1. Mude `VERSAO` em `desafina/__init__.py` e a lista `NOVIDADES` em `desafina/atualizar.py`.
2. Rode `instalador/montar.py`.
3. Crie uma release com a tag `v` + a versão, uma novidade por linha começando com `-`, e anexe o `Desafina-Instalador.exe` com esse nome.

## Usar

- Digite o nome da música ou cole um link do YouTube.
- Em poucos minutos sai a **versão rápida**, que já dá para cantar. A **versão final** é feita depois e entra no lugar dela.
- Na lista **Preparando**, arraste para mudar a ordem, ou pause. Fechou no meio? Continua de onde parou.
- **Cantar junto**: até 4 microfones, uma nota para cada um. **Disputa**: fila, ranking e pódio.

## Por dentro

| Arquivo | O que faz |
|---|---|
| `desafina/servidor.py` | Liga a tela ao resto e cuida da fila; só atende este computador |
| `desafina/motor.py` | Uma cantada: mede a afinação ao vivo e dá a nota |
| `desafina/placa.py` | Processo do som: toca a música e devolve a voz na caixa |
| `desafina/microfone.py` | Limpa a voz e evita microfonia |
| `desafina/audio.py` | Modos rápidos do Windows e medida do delay |
| `desafina/afinacao.py` | Descobre a nota cantada e calcula os pontos |
| `desafina/importar.py` | Baixa e prepara a música em segundo plano |
| `desafina/separar.py` | Separa a voz do instrumental (placa de vídeo ou processador) |
| `desafina/letra.py` | Busca a letra na internet e compara com o que ouviu |
| `desafina/alinhar.py` | Põe cada sílaba no tempo em que é cantada |
| `desafina/ui/` | A tela |

Usa [LRCLIB](https://lrclib.net), modelos do [UVR](https://github.com/TRvlvr/model_repo), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [yt-dlp](https://github.com/yt-dlp/yt-dlp) e [liquid-gl](https://github.com/naughtyduk/liquidGL) (MIT). Para uso em casa.
