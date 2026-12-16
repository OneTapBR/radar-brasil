"""Roda os coletores e depois o gerador. Uma fonte fora do ar não derruba as outras: o site sai
com os dados anteriores daquela fonte.

  python scraper/coletar.py                 # diário: Câmara, Senado, emendas
  python scraper/coletar.py executivo tse   # só estas fontes
  python scraper/coletar.py tudo            # todas
"""
import sys
import time
import traceback

import camara
import emendas
import executivo
import gerar
import judiciario
import presidencia
import senado
import tse
from base import log

FONTES = {"camara": camara.coletar, "senado": senado.coletar, "emendas": emendas.coletar,
          "executivo": executivo.coletar, "tse": tse.coletar,
          "judiciario": judiciario.coletar, "presidencia": presidencia.coletar}
DIARIO = ["camara", "senado", "emendas"]


def main(args):
    escolha = list(FONTES) if "tudo" in args else ([a for a in args if a in FONTES] or DIARIO)
    falhas = []
    for nome in escolha:
        t = time.time()
        try:
            FONTES[nome]()
            log(f"== {nome}: {time.time() - t:.0f}s")
        except Exception:  # noqa: BLE001
            falhas.append(nome)
            log(f"== {nome} FALHOU:\n{traceback.format_exc()}")
    gerar.gerar()
    if falhas:
        log(f"Fontes com falha (mantidos os dados anteriores): {', '.join(falhas)}")
        if len(falhas) == len(escolha):
            sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
