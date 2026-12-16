"""Presidência da República: cartão corporativo (CPGF), viagens da Presidência e dos ministros, e o que o
Executivo mandou ao Congresso (medidas provisórias e projetos), com a situação de cada um."""
import collections
import datetime
import zipfile

from base import ANOS_LEGISLATURA, Cliente, gravar, ler, linhas_csv, log, num, r2

CPGF = "https://portaldatransparencia.gov.br/download-de-dados/cpgf/{ym}"
VIAGENS = "https://portaldatransparencia.gov.br/download-de-dados/viagens/{ano}"
ARQ = "https://dadosabertos.camara.leg.br/arquivos"
PR = "20000"  # órgão superior Presidência da República
SIGILO = "Informações protegidas por sigilo"
INICIO_MANDATO = "2023-01-01"


def meses_atras(n):
    d = datetime.date.today().replace(day=1)
    out = []
    for _ in range(n):
        d = (d - datetime.timedelta(days=1)).replace(day=1)
        out.append(d.strftime("%Y%m"))
    return out


def cartao(cli):
    meses, favorecidos, portadores = [], collections.Counter(), collections.Counter()
    for ym in meses_atras(14):
        try:
            arq = cli.baixar(CPGF.format(ym=ym), nome=f"{ym}_CPGF.zip", max_idade_h=24 * 10)
            zipfile.ZipFile(arq)
        except Exception:  # noqa: BLE001 (mês ainda não publicado)
            continue
        por_ug = collections.Counter()
        n = sig = 0
        for x in linhas_csv(arq, encoding="latin1"):
            if x["CÓDIGO ÓRGÃO SUPERIOR"] != PR:
                continue
            v = num(x["VALOR TRANSAÇÃO"])
            por_ug[x["NOME UNIDADE GESTORA"].strip()] += v
            n += 1
            if x["NOME FAVORECIDO"] == "Sigiloso" or x["TRANSAÇÃO"] == SIGILO:
                sig += v
            else:
                favorecidos[x["NOME FAVORECIDO"].strip()] += v
                portadores[f"{x['NOME PORTADOR'].strip().title()} | {x['NOME UNIDADE GESTORA'].strip()}"] += v
        meses.append({"mes": f"{ym[:4]}-{ym[4:]}", "total": r2(sum(por_ug.values())), "sigiloso": r2(sig), "transacoes": n,
                      "porUnidade": [[k, r2(v)] for k, v in por_ug.most_common()]})
        if len(meses) >= 12:
            break
    meses.sort(key=lambda m: m["mes"])
    return {"meses": meses, "favorecidos": [[k, r2(v)] for k, v in favorecidos.most_common(40)],
            "portadores": [[k, r2(v)] for k, v in portadores.most_common(30)]}


def viagens(cli):
    ano = datetime.date.today().year
    arq = None
    for a in (ano, ano - 1):
        try:
            arq = cli.baixar(VIAGENS.format(ano=a), nome=f"viagens-{a}.zip", max_idade_h=24 * 7)
            zipfile.ZipFile(arq)
            ano = a
            break
        except Exception:  # noqa: BLE001
            arq = None
    if not arq:
        return None
    pr_total = pr_n = sig_n = sig_v = 0.0
    por_viajante = collections.defaultdict(lambda: [0, 0.0, "", ""])
    destinos = collections.Counter()
    por_orgao = collections.Counter()
    ultimas = []
    ne = collections.defaultdict(lambda: {"n": 0, "total": 0.0, "orgao": "", "destinos": collections.Counter(), "lista": []})
    for x in linhas_csv(arq, encoding="latin1", membro=f"{ano}_Viagem.csv"):
        if x["Situação"] != "Realizada":
            continue
        v = num(x["Valor diárias"]) + num(x["Valor passagens"]) + num(x["Valor outros gastos"]) - num(x["Valor devolução"])
        nome = x["Nome"].strip()
        funcao = x["Descrição Função"].strip()
        item = [x["Período - Data de início"], nome.title(), funcao, x["Destinos"][:120], x["Motivo"][:220], r2(v), x["Nome órgão solicitante"]]
        if x["Código do órgão superior"] == PR:
            pr_total += v
            pr_n += 1
            por_orgao[x["Nome órgão solicitante"]] += v
            if nome == SIGILO:
                sig_n += 1
                sig_v += v
            else:
                pv = por_viajante[nome.title()]
                pv[0] += 1
                pv[1] += v
                pv[2] = funcao
                pv[3] = x["Nome órgão solicitante"]
                for d in x["Destinos"].split(","):
                    if d.strip():
                        destinos[d.strip()] += 1
            ultimas.append(item)
        if funcao == "Cargo de Natureza Especial" and nome != SIGILO:
            p = ne[nome.title()]
            p["n"] += 1
            p["total"] += v
            p["orgao"] = x["Nome do órgão superior"]
            for d in x["Destinos"].split(","):
                if d.strip():
                    p["destinos"][d.strip()] += 1
            p["lista"].append(item)
    def data_iso(d):
        return "-".join(reversed(d.split("/"))) if "/" in d else d
    ultimas.sort(key=lambda i: data_iso(i[0]), reverse=True)
    lista_ne = []
    for nome, p in ne.items():
        p["lista"].sort(key=lambda i: data_iso(i[0]), reverse=True)
        lista_ne.append({"nome": nome, "orgao": p["orgao"], "n": p["n"], "total": r2(p["total"]),
                         "destinos": p["destinos"].most_common(5), "viagens": p["lista"][:60]})
    lista_ne.sort(key=lambda p: -p["total"])
    return {"ano": ano, "fonte": VIAGENS.format(ano=ano),
            "presidencia": {"total": r2(pr_total), "n": int(pr_n), "sigilosas": int(sig_n), "valorSigiloso": r2(sig_v),
                            "porOrgao": [[k, r2(v)] for k, v in por_orgao.most_common()],
                            "viajantes": sorted(([k, v[0], r2(v[1]), v[2], v[3]] for k, v in por_viajante.items()), key=lambda r: -r[2])[:80],
                            "destinos": destinos.most_common(40), "ultimas": ultimas[:400]},
            "naturezaEspecial": lista_ne}


def atos(cli):
    """Medidas provisórias e projetos de autoria do Poder Executivo desde o início do mandato."""
    info = {}
    for ano in ANOS_LEGISLATURA:
        for x in linhas_csv(cli.baixar(f"{ARQ}/proposicoes/csv/proposicoes-{ano}.csv")):
            if (x["dataApresentacao"] or "")[:10] >= INICIO_MANDATO:
                info[x["id"]] = x
    lista = {}
    for ano in ANOS_LEGISLATURA:
        for x in linhas_csv(cli.baixar(f"{ARQ}/proposicoesAutores/csv/proposicoesAutores-{ano}.csv")):
            if x["codTipoAutor"] != "30000":
                continue
            p = info.get(x["idProposicao"])
            if not p or p["siglaTipo"] not in ("MPV", "PL", "PLP", "PEC", "PLN", "MSC"):
                continue
            lista[p["id"]] = {"id": int(p["id"]), "t": p["siglaTipo"], "n": p["numero"], "a": p["ano"], "d": (p["dataApresentacao"] or "")[:10],
                              "e": (p["ementa"] or "")[:300], "s": p["ultimoStatus_descricaoSituacao"] or "", "u": p["urlInteiroTeor"] or ""}
    lst = sorted(lista.values(), key=lambda p: p["d"], reverse=True)
    def virou_lei(p):
        return "Norma Jurídica" in p["s"]
    por_tipo = collections.Counter(p["t"] for p in lst)
    mpv = [p for p in lst if p["t"] == "MPV"]
    sit_mpv = collections.Counter("Virou lei" if virou_lei(p) else ("Perdeu a validade" if any(k in p["s"] for k in ("Arquivada", "Perdeu", "Vigência Encerrada", "Rejeitada")) else "Em tramitação ou outra") for p in mpv)
    return {"desde": INICIO_MANDATO, "porTipo": dict(por_tipo), "viraramLei": sum(1 for p in lst if virou_lei(p)),
            "situacaoMPV": dict(sit_mpv), "lista": lst}


def coletar():
    cli = Cliente()
    log("Presidência: cartão corporativo")
    cpgf = cartao(cli)
    log("Presidência: viagens")
    vg = viagens(cli)
    log("Presidência: atos enviados ao Congresso")
    at = atos(cli)
    el = ler("eleicoes/2022/resumo.json", {}) or {}
    exe = ler("executivo/orgaos.json", []) or []
    folha_pr = sorted((o for o in exe if o.get("cod") in ("20101", "20102") or o.get("sup") == "Presidência da República"), key=lambda o: -o["folha"])
    det = ler("executivo/orgao/20101.json", {}) or {}
    comp = collections.defaultdict(lambda: [0, 0.0])
    for x in det.get("pessoas", []):
        c = comp[x[2] or "Sem função"]
        c[0] += 1
        c[1] += x[4]
    composicao = sorted(([k, v[0], r2(v[1])] for k, v in comp.items()), key=lambda r: -r[2])
    gravar("presidencia/resumo.json", {
        "subsidio": 46366.19, "base": "Decreto Legislativo nº 173/2022", "mandato": ["2023-01-01", "2027-01-05"],
        "eleicao2022": (el.get("presidente") or [])[:2],
        "eleicao2026": ((ler("eleicoes/2026/resumo.json", {}) or {}).get("presidente") or [])[:2],
        "cartao": cpgf, "viagens": vg and {k: v for k, v in vg.items() if k != "naturezaEspecial"},
        "atos": {k: v for k, v in at.items() if k != "lista"},
        "composicao": composicao,
        "folhaPresidencia": [{"cod": o["cod"], "nome": o["nome"], "n": o["n"], "folha": o["folha"]} for o in folha_pr],
    })
    gravar("presidencia/atos.json", at["lista"])
    if vg:
        gravar("presidencia/natureza-especial.json", vg["naturezaEspecial"])
    log(f"Presidência pronta: {len(cpgf['meses'])} meses de cartão, {len(at['lista'])} atos")


if __name__ == "__main__":
    coletar()
