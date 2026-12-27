#!/usr/bin/env python3
"""Icones do app para o macOS, com Pillow. Rodar na raiz do RustDesk, com res/icon.png ja baixado.

  icones_mac.py gerar                 gera os PNG (tamanhos do app e icone da barra de menus)
  icones_mac.py pbm ORIGEM DESTINO    PBM (P4) sobre fundo branco, para o potrace
"""
import os
import shutil
import sys

from PIL import Image, ImageChops, ImageFilter

ICONE = "res/icon.png"
APPICON = "flutter/macos/Runner/Assets.xcassets/AppIcon.appiconset"
LADO_BARRA = 64
MARGEM_BARRA = 4  # cerca de 6% de cada lado
# distancia da cor da placa: ate PERTO e placa (transparente), de LONGE em diante e desenho (opaco)
PERTO, LONGE = 24, 72
MINIMO, MAXIMO = 0.08, 0.65  # parte opaca aceitavel do icone da barra


class Erro(Exception):
    pass


def abrir(caminho):
    try:
        with Image.open(caminho) as imagem:
            return imagem.convert("RGBA")
    except OSError as e:
        raise Erro("nao abriu o icone %s: %s" % (caminho, e))


def redimensionar(imagem, lado):
    return imagem.resize((lado, lado), Image.Resampling.LANCZOS)


def salvar(imagem, caminho):
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    imagem.save(caminho, format="PNG")


def pbm(origem, destino):
    imagem = abrir(origem)
    fundo = Image.new("RGBA", imagem.size, (255, 255, 255, 255))
    cinza = Image.alpha_composite(fundo, imagem).convert("L")
    # limiar, sem pontilhado; no modo "1" o Pillow grava o preto como bit 1 do P4
    cinza.point(lambda v: 255 if v >= 128 else 0).convert("1", dither=Image.Dither.NONE).save(destino, format="PPM")


def barra_de_menus(imagem):
    """Desenho 'template' para a barra de menus: o macOS so usa o alfa."""
    cheio = imagem.getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox()
    if not cheio:
        raise Erro("icone vazio: nada opaco para desenhar na barra de menus")
    esquerda, topo, direita, base = cheio
    # cor da placa: perto do topo, no meio
    placa = imagem.getpixel(((esquerda + direita) // 2, topo + max(1, (base - topo) // 25)))[:3]
    diferenca = ImageChops.difference(imagem.convert("RGB"), Image.new("RGB", imagem.size, placa))
    r, g, b = diferenca.split()
    distancia = ImageChops.lighter(ImageChops.lighter(r, g), b)
    alfa = distancia.point(lambda v: max(0, min(255, (v - PERTO) * 255 // (LONGE - PERTO))))
    # a borda arredondada da placa (serrilhado) nao e desenho: so vale o que esta um pouco para dentro dela
    dentro = imagem.getchannel("A").point(lambda v: 255 if v >= 250 else 0)
    dentro = dentro.filter(ImageFilter.MinFilter(max(3, imagem.width // 100 | 1)))
    alfa = ImageChops.multiply(alfa, dentro)
    caixa = alfa.point(lambda v: 255 if v >= 64 else 0).getbbox()
    if not caixa:
        raise Erro("icone da barra de menus vazio: nada difere da cor da placa %s" % (placa,))
    alfa = alfa.crop(caixa)
    escala = (LADO_BARRA - 2 * MARGEM_BARRA) / max(alfa.size)
    tamanho = tuple(max(1, round(v * escala)) for v in alfa.size)
    alfa = alfa.resize(tamanho, Image.Resampling.LANCZOS)
    tela = Image.new("L", (LADO_BARRA, LADO_BARRA), 0)
    tela.paste(alfa, ((LADO_BARRA - tamanho[0]) // 2, (LADO_BARRA - tamanho[1]) // 2))
    opaco = sum(tela.histogram()[128:]) / (LADO_BARRA * LADO_BARRA)
    if not MINIMO <= opaco <= MAXIMO:
        raise Erro("icone da barra de menus com %.0f%% opaco (aceito de %.0f%% a %.0f%%)"
                   % (opaco * 100, MINIMO * 100, MAXIMO * 100))
    preto = Image.new("L", tela.size, 0)
    return Image.merge("RGBA", (preto, preto, preto, tela))


def gerar():
    icone = abrir(ICONE)
    barra = barra_de_menus(icone)  # primeiro o que pode reprovar
    for lado in (32, 64, 128):
        salvar(redimensionar(icone, lado), "res/%dx%d.png" % (lado, lado))
    for destino in ("flutter/assets/icon.png", "rustdesk/data/flutter_assets/assets/icon.png"):
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        shutil.copyfile(ICONE, destino)
    for lado in (16, 32, 64, 128, 256, 512, 1024):
        salvar(redimensionar(icone, lado), "%s/app_icon_%d.png" % (APPICON, lado))
    salvar(redimensionar(icone, 128), "res/mac-icon.png")
    for tema in ("dark", "light"):
        salvar(barra, "res/mac-tray-%s-x2.png" % tema)


def main(argv):
    try:
        if argv == ["gerar"]:
            gerar()
        elif len(argv) == 3 and argv[0] == "pbm":
            pbm(argv[1], argv[2])
        else:
            print("::error::icones_mac.py: uso: gerar | pbm ORIGEM DESTINO")
            return 2
    except Erro as e:
        print("::error::icones_mac.py: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
