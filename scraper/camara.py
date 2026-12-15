"""Câmara dos Deputados: deputados, proposições, votos nominais, cota parlamentar (CEAP),
gabinete (secretários parlamentares com o salário do nível do cargo) e a folha consolidada."""
import collections
import io
import re

from base import (ANOS_LEGISLATURA, INICIO_LEGISLATURA, LEGISLATURA, Cliente, chave_nome, gravar,
                  linhas_csv, log, num, r2)

API = "https://dadosabertos.camara.leg.br/api/v2"
ARQ = "https://dadosabertos.camara.leg.br/arquivos"
TABELA_FC = "https://www2.camara.leg.br/transparencia/recursos-humanos/remuneracao/tabelas-de-remuneracao/tabelafuncaocomissionada"
FOLHA = "https://www2.camara.leg.br/transparencia/recursos-humanos/remuneracao/relatorios-consolidados-por-ano-e-mes/{ano}/{mes}-de-{ano}-csv"
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]

# Tipos que viram lei ou mudam a Constituição: estes aparecem na lista de cada deputado.
TIPOS_LISTA = {"PL", "PLP", "PEC", "PDL", "PRC", "PLV", "PLN"}

# Tabela de 2026 (vencimento do nível SP). O salário bruto é o dobro: vencimento + Gratificação
# de Representação de Gabinete (GRG) de 100%. É lida de novo do PDF oficial a cada coleta.
SP_PADRAO = {1: 1710.83, 2: 1906.12, 3: 2101.45, 4: 2296.72, 5: 2492.06, 6: 2687.34, 7: 2882.65,
             8: 3077.95, 9: 3273.26, 10: 3468.54, 11: 3663.85, 12: 4054.45, 13: 4445.03, 14: 4835.65,
             15: 5226.24, 16: 5616.84, 17: 6202.74, 18: 6788.64, 19: 7374.54, 20: 7960.44, 21: 8546.34,
             22: 9327.56, 23: 10108.74, 24: 11544.10, 25: 12979.45}


def tabela_sp(cli):
    try:
        import pypdf
        r = cli.get(TABELA_FC)
        txt = "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(r.content)).pages)
        t = {int(n): num(v) for n, v in re.findall(r"SP-(\d+)\s*\(\d\)\s*([\d.]+,\d\d)", txt)}
        if len(t) >= 20:
            return t
    except Exception as e:  # noqa: BLE001
        log(f"  tabela SP: usando a padrão ({e})")
    return dict(SP_PADRAO)


def deputados(cli):
    todos = cli.json(f"{API}/deputados", {"idLegislatura": LEGISLATURA, "itens": 1000, "ordem": "ASC", "ordenarPor": "nome"})["dados"]
    atuais = {d["id"] for d in cli.json(f"{API}/deputados", {"itens": 1000})["dados"]}
    vistos, saida = set(), []
    for d in todos:
        if d["id"] in vistos:
            continue
        vistos.add(d["id"])
        det = (cli.json(f"{API}/deputados/{d['id']}", ok404=True) or {}).get("dados", {})
        st = det.get("ultimoStatus", {})
        gab = st.get("gabinete") or {}
        saida.append({
            "id": d["id"], "nome": st.get("nomeEleitoral") or d["nome"], "nomeCivil": det.get("nomeCivil"),
            "partido": st.get("siglaPartido") or d["siglaPartido"], "uf": st.get("siglaUf") or d["siglaUf"],
            "foto": d["urlFoto"], "email": st.get("email") or d.get("email"),
            "situacao": st.get("situacao"), "condicao": st.get("condicaoEleitoral"),
            "emExercicio": d["id"] in atuais, "nascimento": det.get("dataNascimento"),
            "municipioNascimento": det.get("municipioNascimento"), "escolaridade": det.get("escolaridade"),
            "sexo": det.get("sexo"), "redes": det.get("redeSocial") or [],
            "gabinete": {k: gab.get(k) for k in ("predio", "sala", "andar", "telefone")} if gab else None,
        })
    log(f"  {len(saida)} deputados na legislatura ({len(atuais)} em exercício)")
    return saida


def proposicoes(cli, ids):
    """Proposições apresentadas na legislatura, por deputado autor."""
    info = {}
    for ano in ANOS_LEGISLATURA:
        for x in linhas_csv(cli.baixar(f"{ARQ}/proposicoes/csv/proposicoes-{ano}.csv")):
            data = (x["dataApresentacao"] or "")[:10]
            if data < INICIO_LEGISLATURA:
                continue
            info[x["id"]] = (x["siglaTipo"], x["numero"], x["ano"], data, (x["ementa"] or "")[:280],
                             x["ultimoStatus_descricaoSituacao"] or "", x["urlInteiroTeor"] or "")
    por_dep = collections.defaultdict(lambda: {"tipos": collections.Counter(), "primeiro": collections.Counter(), "lista": [], "leis": 0})
    for ano in ANOS_LEGISLATURA:
        for x in linhas_csv(cli.baixar(f"{ARQ}/proposicoesAutores/csv/proposicoesAutores-{ano}.csv")):
            try:
                dep = int(x["idDeputadoAutor"] or 0)
            except ValueError:
                continue
            p = info.get(x["idProposicao"])
            if dep not in ids or not p:
                continue
            reg = por_dep[dep]
            primeiro = x["ordemAssinatura"] == "1"
            reg["tipos"][p[0]] += 1
            if primeiro:
                reg["primeiro"][p[0]] += 1
            if p[0] in TIPOS_LISTA:
                virou = "Norma Jurídica" in p[5]
                reg["leis"] += 1 if (virou and primeiro) else 0
                reg["lista"].append({"id": int(x["idProposicao"]), "t": p[0], "n": p[1], "a": p[2], "d": p[3],
                                     "e": p[4], "s": p[5], "u": p[6], "p": 1 if primeiro else 0})
    for reg in por_dep.values():
        reg["lista"].sort(key=lambda p: p["d"], reverse=True)
    log(f"  {len(info)} proposições na legislatura")
    return por_dep


def votos(cli, ids):
    """Votações nominais e o voto de cada deputado."""
    votacoes = {}
    for ano in ANOS_LEGISLATURA:
        for x in linhas_csv(cli.baixar(f"{ARQ}/votacoes/csv/votacoes-{ano}.csv")):
            if (x["data"] or "") < INICIO_LEGISLATURA:
                continue
            votacoes[x["id"]] = x
    por_dep = collections.defaultdict(list)
    usadas = {}
    for ano in ANOS_LEGISLATURA:
        for x in linhas_csv(cli.baixar(f"{ARQ}/votacoesVotos/csv/votacoesVotos-{ano}.csv")):
            v = votacoes.get(x["idVotacao"])
            try:
                dep = int(x["deputado_id"])
            except ValueError:
                continue
            if not v or dep not in ids:
                continue
            por_dep[dep].append([x["idVotacao"], x["voto"]])
            usadas[x["idVotacao"]] = v
    lista = {}
    for vid, v in usadas.items():
        lista[vid] = {"d": v["data"], "o": v["siglaOrgao"], "desc": (v["descricao"] or "")[:400],
                      "prop": v["ultimaApresentacaoProposicao_descricao"][:200] if v["ultimaApresentacaoProposicao_descricao"] else "",
                      "idProp": v["ultimaApresentacaoProposicao_idProposicao"] or None,
                      "ap": v["aprovacao"], "sim": int(v["votosSim"] or 0), "nao": int(v["votosNao"] or 0),
                      "out": int(v["votosOutros"] or 0)}
    log(f"  {len(lista)} votações nominais")
    return por_dep, lista


def cota(cli, ids):
    """Cota para o Exercício da Atividade Parlamentar (reembolsos)."""
    por_dep = collections.defaultdict(lambda: {"anos": collections.Counter(), "cat": collections.Counter(),
                                               "forn": collections.Counter(), "meses": collections.Counter(), "docs": []})
    for ano in ANOS_LEGISLATURA:
        z = cli.baixar(f"https://www.camara.leg.br/cotas/Ano-{ano}.csv.zip")
        for x in linhas_csv(z):
            try:
                dep = int(x["ideCadastro"] or 0)
            except ValueError:
                continue
            if dep not in ids:
                continue
            v = num(x["vlrLiquido"])
            reg = por_dep[dep]
            reg["anos"][ano] += v
            reg["cat"][x["txtDescricao"].strip().title()] += v
            forn = f"{x['txtFornecedor'].strip()} | {x['txtCNPJCPF']}"
            reg["forn"][forn] += v
            reg["meses"][f"{x['numAno']}-{int(x['numMes'] or 0):02d}"] += v
            reg["docs"].append([(x["datEmissao"] or "")[:10], x["txtDescricao"].strip().title(), x["txtFornecedor"].strip(), r2(v), x["urlDocumento"] or ""])
    for reg in por_dep.values():
        reg["docs"].sort(key=lambda d: d[0], reverse=True)
    return por_dep


def gabinetes(cli, ids):
    """Secretários parlamentares lotados em cada gabinete, com o salário bruto do nível do cargo."""
    sp = tabela_sp(cli)
    por_dep = collections.defaultdict(list)
    outros = collections.Counter()
    for x in linhas_csv(cli.baixar(f"{ARQ}/funcionarios/csv/funcionarios.csv", max_idade_h=20)):
        m = re.search(r"/deputados/(\d+)", x["uriLotacao"] or "")
        if x["grupo"] != "Secretário Parlamentar" or not m:
            outros[x["grupo"]] += 1
            continue
        dep = int(m.group(1))
        if dep not in ids:
            continue
        nivel = re.match(r"SP(\d+)", x["cargo"] or "")
        venc = sp.get(int(nivel.group(1))) if nivel else None
        por_dep[dep].append({"nome": x["nome"].title(), "cargo": x["cargo"], "nivel": int(nivel.group(1)) if nivel else None,
                             "bruto": r2(venc * 2) if venc else None, "desde": x["dataInicioHistorico"] or x["dataNomeacao"]})
    for lst in por_dep.values():
        lst.sort(key=lambda s: -(s["bruto"] or 0))
    return por_dep, sp, dict(outros)


def folha(cli):
    """Folha consolidada mais recente da Câmara (sem nomes; a Câmara publica por cargo individualizado)."""
    import datetime
    hoje = datetime.date.today()
    for atraso in range(1, 5):
        m = (hoje.month - atraso - 1) % 12 + 1
        a = hoje.year if hoje.month - atraso >= 1 else hoje.year - 1
        url = FOLHA.format(ano=a, mes=MESES[m - 1])
        try:
            arq = cli.baixar(url, nome=f"camara-folha-{a}-{m:02d}.csv", max_idade_h=24 * 20)
        except (RuntimeError, FileNotFoundError):
            continue
        grupos = collections.defaultdict(lambda: {"n": 0, "bruto": 0.0, "liquido": 0.0, "max": 0.0})
        for x in linhas_csv(arq, encoding="latin1"):
            g = x.get("Grupo Funcional")
            if not g:
                continue
            bruto = sum(num(x[k]) for k in ("Remuneração Fixa", "Vantagens de Natureza Pessoal", "Função ou Cargo em Comissão",
                                             "Gratificação Natalina", "Férias (1/3 Constitucional)",
                                             "Outras Remunerações Eventuais/Provisórias(*)", "Abono de Permanência"))
            gg = grupos[g]
            gg["n"] += 1
            gg["bruto"] += bruto
            gg["liquido"] += num(x["Remuneração Após Descontos Obrigatórios"])
            gg["max"] = max(gg["max"], bruto)
        if grupos:
            return {"mes": f"{a}-{m:02d}", "fonte": url,
                    "grupos": {k: {kk: r2(vv) if isinstance(vv, float) else vv for kk, vv in v.items()} for k, v in grupos.items()}}
    return None


def coletar():
    cli = Cliente()
    log("Câmara: deputados")
    deps = deputados(cli)
    ids = {d["id"] for d in deps}
    log("Câmara: proposições")
    props = proposicoes(cli, ids)
    log("Câmara: votações")
    vts, votacoes = votos(cli, ids)
    log("Câmara: cota parlamentar")
    cts = cota(cli, ids)
    log("Câmara: gabinetes")
    gabs, sp, _ = gabinetes(cli, ids)
    log("Câmara: folha consolidada")
    fl = folha(cli)

    total_votacoes_plen = sum(1 for v in votacoes.values() if v["o"] == "PLEN")
    resumo = []
    for d in deps:
        p = props.get(d["id"], {"tipos": {}, "primeiro": {}, "lista": [], "leis": 0})
        vv = vts.get(d["id"], [])
        cont = collections.Counter(v for _, v in vv)
        plen = sum(1 for vid, _ in vv if votacoes[vid]["o"] == "PLEN")
        c = cts.get(d["id"])
        g = gabs.get(d["id"], [])
        folha_gab = sum(s["bruto"] or 0 for s in g)
        detalhe = dict(d)
        detalhe.update({
            "proposicoes": {"porTipo": dict(p["tipos"]), "primeiroAutor": dict(p["primeiro"]), "viraramLei": p["leis"], "lista": p["lista"]},
            "votos": {"contagem": dict(cont), "plenario": plen, "lista": vv},
            "cota": None if not c else {"porAno": {str(k): r2(v) for k, v in c["anos"].items()},
                                        "porCategoria": {k: r2(v) for k, v in c["cat"].most_common()},
                                        "porMes": {k: r2(v) for k, v in sorted(c["meses"].items())},
                                        "fornecedores": [[k, r2(v)] for k, v in c["forn"].most_common(25)],
                                        "documentos": c["docs"][:120]},
            "gabineteEquipe": g,
            "salario": 46366.19,
        })
        gravar(f"camara/dep/{d['id']}.json", detalhe)
        resumo.append({
            "id": d["id"], "nome": d["nome"], "partido": d["partido"], "uf": d["uf"], "foto": d["foto"],
            "ex": 1 if d["emExercicio"] else 0, "sexo": d["sexo"],
            "props": sum(p["tipos"].values()), "pl": sum(v for k, v in p["primeiro"].items() if k in TIPOS_LISTA),
            "leis": p["leis"], "votos": len(vv), "plen": plen,
            "pres": round(100 * plen / total_votacoes_plen, 1) if total_votacoes_plen and d["emExercicio"] else None,
            "cota": r2(sum(c["anos"].values())) if c else 0, "cotaAno": r2(c["anos"].get(ANOS_LEGISLATURA[-1], 0)) if c else 0,
            "equipe": len(g), "folhaGab": r2(folha_gab),
        })
    gravar("camara/deputados.json", resumo)
    gravar("camara/votacoes.json", votacoes)
    gravar("camara/info.json", {"tabelaSP": {str(k): v for k, v in sorted(sp.items())}, "folha": fl,
                                "votacoesPlenario": total_votacoes_plen, "legislatura": LEGISLATURA,
                                "salarioDeputado": 46366.19, "secretariosTotal": sum(len(v) for v in gabs.values())})
    log(f"Câmara pronta: {len(resumo)} deputados")
    return resumo


def chave(d):
    return chave_nome(d["nome"])


if __name__ == "__main__":
    coletar()
