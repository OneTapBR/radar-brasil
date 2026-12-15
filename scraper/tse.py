"""Eleições (TSE): votos de cada candidato a presidente, governador, senador, deputado federal e
deputado estadual/distrital, em 2022 (quem está no cargo) e 2026 (quem assume em 2027)."""
import collections
import json
import zipfile

from base import CACHE, Cliente, chave_nome, gravar, linhas_csv, log, slug

CAND = "https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_{ano}.zip"
VOTOS = "https://cdn.tse.jus.br/estatistica/sead/odsele/votacao_candidato_munzona/votacao_candidato_munzona_{ano}.zip"
CARGOS = {"PRESIDENTE": "presidente", "GOVERNADOR": "governador", "SENADOR": "senador",
          "DEPUTADO FEDERAL": "depFederal", "DEPUTADO ESTADUAL": "depEstadual", "DEPUTADO DISTRITAL": "depEstadual"}
ELEITO = {"ELEITO", "ELEITO POR QP", "ELEITO POR MÉDIA", "ELEITO POR MEDIA"}
UFS = ["AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR",
       "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"]


def candidatos(arq):
    z = zipfile.ZipFile(arq)
    membro = next(n for n in z.namelist() if n.endswith("_BRASIL.csv"))
    cands = {}
    for x in linhas_csv(arq, encoding="latin1", membro=membro):
        cargo = CARGOS.get(x["DS_CARGO"].upper())
        if not cargo:
            continue
        sq = x["SQ_CANDIDATO"]
        sit = x["DS_SIT_TOT_TURNO"].upper()
        c = cands.get(sq)
        if not c:
            c = cands[sq] = {"sq": sq, "cargo": cargo, "uf": x["SG_UF"] if x["SG_UF"] != "BR" else "BR",
                             "nome": x["NM_URNA_CANDIDATO"].title(), "nomeCivil": x["NM_CANDIDATO"].title(),
                             "num": x["NR_CANDIDATO"], "partido": x["SG_PARTIDO"], "federacao": x["SG_FEDERACAO"] if x["SG_FEDERACAO"] != "#NULO" else "",
                             "coligacao": x["NM_COLIGACAO"], "ocupacao": x["DS_OCUPACAO"].title(), "genero": x["DS_GENERO"][:1],
                             "instrucao": x["DS_GRAU_INSTRUCAO"].title(), "raca": x["DS_COR_RACA"].title(), "nasc": x["DT_NASCIMENTO"],
                             "situacaoCand": x["DS_SITUACAO_CANDIDATURA"], "resultado": "", "votos": [0, 0], "eleito": False}
        if sit not in ("#NULO", "#NE", ""):
            # No 2º turno a linha traz o resultado final; ela vence a do 1º.
            if int(x["NR_TURNO"]) == 2 or not c["resultado"]:
                c["resultado"] = sit.title()
            c["eleito"] = c["eleito"] or sit in ELEITO or (int(x["NR_TURNO"]) == 2 and sit == "ELEITO")
    log(f"  {len(cands)} candidaturas")
    return cands


def votos(arq, cands):
    z = zipfile.ZipFile(arq)
    nomes = [n for n in z.namelist() if n.endswith(".csv") and not n.endswith("_BRASIL.csv")]
    eleitos = {sq for sq, c in cands.items() if c["eleito"]}
    munis = collections.defaultdict(collections.Counter)
    for n in nomes:
        log(f"  votos: {n}")
        for x in linhas_csv(arq, encoding="latin1", membro=n):
            c = cands.get(x["SQ_CANDIDATO"])
            if not c:
                continue
            try:
                v = int(x["QT_VOTOS_NOMINAIS"] or 0)
            except ValueError:
                continue
            t = int(x["NR_TURNO"]) - 1
            if 0 <= t <= 1:
                c["votos"][t] += v
            if x["SQ_CANDIDATO"] in eleitos and t == 0:
                munis[x["SQ_CANDIDATO"]][f"{x['NM_MUNICIPIO'].title()}-{x['SG_UF']}"] += v
    for sq, m in munis.items():
        cands[sq]["municipios"] = m.most_common(15)


def processar(ano, cli):
    carq = cli.baixar(CAND.format(ano=ano), max_idade_h=24 * 7)
    varq = cli.baixar(VOTOS.format(ano=ano), max_idade_h=24 * 7)
    marca = CACHE / f"tse-{ano}.feito"
    assinatura = f"{carq.stat().st_size}-{carq.stat().st_mtime_ns}-{varq.stat().st_size}"
    if marca.exists() and marca.read_text() == assinatura:
        log(f"  TSE {ano}: sem mudança desde a última leitura")
        return
    log(f"TSE {ano}: candidatos")
    cands = candidatos(carq)
    log(f"TSE {ano}: votos (arquivo grande, demora)")
    votos(varq, cands)

    por_uf = collections.defaultdict(lambda: collections.defaultdict(list))
    for c in cands.values():
        if c["situacaoCand"] not in ("APTO", "DEFERIDO", "DEFERIDO COM RECURSO") and not c["eleito"] and not any(c["votos"]):
            continue
        por_uf[c["uf"]][c["cargo"]].append(c)
    resumo = {"ano": ano, "ufs": {}, "presidente": []}
    for uf, cargos in por_uf.items():
        saida = {}
        for cargo, lst in cargos.items():
            lst.sort(key=lambda c: (-int(c["eleito"]), -max(c["votos"]), c["nome"]))
            saida[cargo] = lst if cargo in ("presidente", "governador", "senador") else [c for c in lst if c["eleito"] or max(c["votos"]) > 0]
        gravar(f"eleicoes/{ano}/{uf}.json", {"ano": ano, "uf": uf, "cargos": saida})
        if uf == "BR":
            resumo["presidente"] = [{k: c[k] for k in ("nome", "partido", "num", "votos", "resultado", "eleito")} for c in saida.get("presidente", [])]
        else:
            resumo["ufs"][uf] = {
                "governador": [{k: c[k] for k in ("nome", "partido", "votos", "resultado", "eleito")} for c in saida.get("governador", []) if c["eleito"]],
                "senadores": [{k: c[k] for k in ("nome", "partido", "votos")} for c in saida.get("senador", []) if c["eleito"]],
                "depFederal": sum(1 for c in saida.get("depFederal", []) if c["eleito"]),
                "depEstadual": sum(1 for c in saida.get("depEstadual", []) if c["eleito"]),
            }
    # Índice de eleitos para cruzar com os parlamentares (nome de urna normalizado -> votos).
    indice = {}
    for c in cands.values():
        if c["eleito"] and c["cargo"] in ("depFederal", "senador", "governador", "presidente"):
            indice[f"{c['cargo']}|{c['uf']}|{chave_nome(c['nome'])}"] = [max(c["votos"]), c["nomeCivil"], c["partido"]]
    resumo["indice"] = indice
    gravar(f"eleicoes/{ano}/resumo.json", resumo)
    marca.write_text(assinatura)
    log(f"TSE {ano}: pronto")


def coletar(anos=(2022, 2026)):
    cli = Cliente()
    for ano in anos:
        processar(ano, cli)


if __name__ == "__main__":
    import sys
    coletar(tuple(int(a) for a in sys.argv[1:]) or (2022, 2026))
