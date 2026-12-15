"""Peças comuns aos coletores: acesso HTTP educado, cache de arquivos grandes e gravação dos JSON do site."""
import csv
import gzip
import io
import json
import os
import re
import sys
import time
import unicodedata
import zipfile
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("RADAR_CACHE", RAIZ / ".cache"))
DADOS = RAIZ / "site" / "dados"
REFERENCIA = RAIZ / "referencia"
AGENTE = "RadarBrasil/1.0 (monitoramento cidadao de dados publicos; github.com/OneTapBR/radar-brasil)"

# A legislatura 57 (2023-2027) começou em 1º de fevereiro de 2023.
LEGISLATURA = 57
INICIO_LEGISLATURA = "2023-02-01"
ANOS_LEGISLATURA = [2023, 2024, 2025, 2026]

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Cliente:
    def __init__(self, pausa=0.1, tentativas=5, tempo=120):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = AGENTE
        self.pausa, self.tentativas, self.tempo = pausa, tentativas, tempo

    def get(self, url, params=None, headers=None, ok404=False):
        for i in range(self.tentativas):
            try:
                r = self.s.get(url, params=params, headers=headers, timeout=self.tempo)
                if r.status_code == 404 and ok404:
                    return None
                r.raise_for_status()
                time.sleep(self.pausa)
                return r
            except requests.RequestException as e:
                if i == self.tentativas - 1:
                    raise RuntimeError(f"falhou: {url} ({e})") from e
                log(f"  erro em {url} ({e}); tentando de novo")
                time.sleep(4 * (i + 1))

    def json(self, url, params=None, ok404=False):
        r = self.get(url, params, headers={"Accept": "application/json"}, ok404=ok404)
        return r.json() if r is not None else None

    def baixar(self, url, nome=None, max_idade_h=20):
        """Baixa um arquivo para o cache. Se o cache é recente, ou o servidor diz que não mudou, reaproveita."""
        CACHE.mkdir(parents=True, exist_ok=True)
        destino = CACHE / (nome or url.rstrip("/").split("/")[-1])
        meta = destino.with_suffix(destino.suffix + ".meta")
        if destino.exists() and time.time() - destino.stat().st_mtime < max_idade_h * 3600:
            return destino
        cab = {}
        if destino.exists() and meta.exists():
            m = json.loads(meta.read_text())
            if m.get("etag"):
                cab["If-None-Match"] = m["etag"]
            if m.get("modificado"):
                cab["If-Modified-Since"] = m["modificado"]
        for i in range(self.tentativas):
            try:
                with self.s.get(url, headers=cab, stream=True, timeout=self.tempo) as r:
                    if r.status_code == 304:
                        destino.touch()
                        return destino
                    if r.status_code in (403, 404) and not destino.exists():
                        # Arquivo ainda não publicado (ex.: mês que não fechou): não adianta insistir.
                        raise FileNotFoundError(f"{url} ({r.status_code})")
                    r.raise_for_status()
                    tmp = destino.with_suffix(destino.suffix + ".parcial")
                    with open(tmp, "wb") as f:
                        for bloco in r.iter_content(1 << 20):
                            f.write(bloco)
                    tmp.replace(destino)
                    meta.write_text(json.dumps({"etag": r.headers.get("ETag"),
                                                "modificado": r.headers.get("Last-Modified")}))
                    log(f"  baixado {destino.name} ({destino.stat().st_size / 1e6:.1f} MB)")
                    return destino
            except requests.RequestException as e:
                if i == self.tentativas - 1:
                    if destino.exists():
                        log(f"  {url} indisponível ({e}); usando a cópia anterior")
                        return destino
                    raise RuntimeError(f"falhou: {url} ({e})") from e
                log(f"  erro baixando {url} ({e}); tentando de novo")
                time.sleep(10 * (i + 1))


def linhas_csv(origem, encoding="utf-8-sig", sep=";", membro=None):
    """Lê um CSV (solto ou dentro de um zip) como dicionários, sem carregar tudo na memória."""
    origem = Path(origem)
    if origem.suffix == ".zip":
        z = zipfile.ZipFile(origem)
        nome = membro or next(n for n in z.namelist() if n.lower().endswith(".csv"))
        bruto = z.open(nome)
    else:
        bruto = open(origem, "rb")
    texto = io.TextIOWrapper(bruto, encoding=encoding, errors="replace", newline="")
    yield from csv.DictReader(texto, delimiter=sep)


def num(v):
    """'1.234,56' ou '1234.56' -> float."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    v = v.strip().replace("R$", "").strip()
    if not v or v in ("-", "#NULO", "Sem informação"):
        return 0.0
    if "," in v:
        v = v.replace(".", "").replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return 0.0


def chave_nome(s):
    """Normaliza nomes para cruzar fontes: sem acento, maiúsculo, sem pontuação nem títulos."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    s = re.sub(r"[^A-Z ]", " ", s)
    s = re.sub(r"\b(DR|DRA|PROF|PROFA|PASTOR|PASTORA|DELEGADO|DELEGADA|CORONEL|CAPITAO|GENERAL|SARGENTO|SUBTENENTE|CABO|SOLDADO|MAJOR|COMANDANTE|DEP|SEN)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", chave_nome(s).lower()).strip("-")


def r2(v):
    return round(v + 0.0, 2)


def gravar(caminho, obj):
    """Grava JSON compacto em site/dados. Devolve o tamanho em bytes."""
    p = DADOS / caminho
    p.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    p.write_text(txt, encoding="utf-8")
    return len(txt.encode())


def ler(caminho, padrao=None):
    p = DADOS / caminho
    if not p.exists():
        return padrao
    return json.loads(p.read_text(encoding="utf-8"))


def referencia(nome):
    return json.loads((REFERENCIA / nome).read_text(encoding="utf-8"))


def agora_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")
