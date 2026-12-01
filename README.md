# vsync-vm

Painel em Python que instala e controla um desktop Linux (XFCE) dentro do Termux.

## Instalacao em uma linha

Com o Termux aberto, cole isto e pronto — baixa o painel, instala o Python e abre:

```bash
pkg update -y && pkg install -y python && curl -fsSL https://raw.githubusercontent.com/cntAlt-Tcc/vsync-vm/main/vsync.py -o ~/vsync.py && python ~/vsync.py
```

Na primeira execucao o painel pede a key, baixa o desktop inteiro e confere pacote por pacote. Depois disso, para abrir de novo:

```bash
python ~/vsync.py
```

> O APK **Termux:X11** precisa estar instalado para o desktop aparecer na tela.

## O que faz

- valida uma key de acesso antes de liberar o painel
- na primeira execucao baixa e instala os pacotes do desktop (XFCE, Thunar, Mousepad, htop, screenshooter), conferindo item por item o que foi instalado
- mostra as informacoes do aparelho: modelo, marca, Android, arquitetura, nucleos, memoria, disco, bateria, IP e kernel
- liga e desliga o servidor X11 + XFCE no display `:1`

## Requisitos

- Termux e Termux:X11 (os APKs sao instalados manualmente)
- `pkg install python -y`

## Uso

```bash
python vsync.py                      # painel
python vsync.py --demo               # previa da interface, sem Termux
python vsync.py --verify             # so o diagnostico dos pacotes
python vsync.py --reinstall          # forcar reinstalacao
python vsync.py --reset-license      # apagar a licenca local
python vsync.py --hash-key SUA-KEY   # gerar hash para VALID_KEY_HASHES
```

As keys validas ficam em `VALID_KEYS` (texto puro) ou `VALID_KEY_HASHES` (recomendado ao distribuir o arquivo) no topo de `vsync.py`.

## Estrutura local

| Caminho | Funcao |
| --- | --- |
| `~/.vsync-vm/license.json` | licenca ativada (hash da key + aparelho) |
| `~/.vsync-vm/state.json` | marca a instalacao concluida |
| `~/.vsync-vm/install.log` | log completo da instalacao |
| `~/bin/pc` | script de boot do desktop |
