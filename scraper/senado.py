"""Senado Federal: senadores, matérias de autoria, votos nominais, CEAPS, gabinetes com nome e salário
de cada servidor (o Senado publica a folha nominal), a folha inteira e os terceirizados."""
import collections
import datetime

from base import (ANOS_LEGISLATURA, INICIO_LEGISLATURA, Cliente, chave_nome, gravar, log, num, r2)

LEGIS = "https://legis.senado.leg.br/dadosabertos"
ADM = "https://adm.senado.gov.br/adm-dadosabertos/api/v1"
TIPOS_LISTA = {"PL", "PLP", "PEC", "PDL", "PRS", "PLS", "PLC", "PDS"}

CAMPOS_BRUTO = ("remuneracao_basica", "vantagens_pessoais", "funcao_comissionada", "gratificacao_natalina",
                "horas_extras", "outras_eventuais", "abono_permanencia")


def senadores(cli):
    d = cli.json(f"{LEGIS}/senador/lista/atual.json")["ListaParlamentarEmExercicio"]["Parlamentares"]["Parlamentar"]
    saida = []
    for p in d:
        i, m = p["IdentificacaoParlamentar"], p.get("Mandato", {})
        sup = (m.get("Suplentes") or {}).get("Suplente") or []
        if isinstance(sup, dict):
            sup = [sup]
        fim = ((m.get("SegundaLegislaturaDoMandato") or {}).get("DataFim")
               or (m.get("PrimeiraLegislaturaDoMandato") or {}).get("DataFim"))
        saida.append({
            "id": int(i["CodigoParlamentar"]), "nome": i["NomeParlamentar"], "nomeCivil": i.get("NomeCompletoParlamentar"),
            "partido": i.get("SiglaPartidoParlamentar"), "uf": i.get("UfParlamentar"), "foto": i.get("UrlFotoParlamentar", "").replace("http://", "https://"),
            "email": i.get("EmailParlamentar"), "pagina": i.get("UrlPaginaParlamentar"), "sexo": (i.get("SexoParlamentar") or "")[:1],
            "bloco": (i.get("Bloco") or {}).get("NomeBloco"), "mesa": i.get("MembroMesa") == "Sim",
            "participacao": m.get("DescricaoParticipacao"), "fimMandato": fim,
            "suplentes": [s.get("NomeParlamentar") for s in sup],
        })
    log(f"  {len(saida)} senadores em exercício")
    return saida


def materias(cli, sen):
    por = {}
    hoje = datetime.date.today().isoformat()
    for s in sen:
        lst = cli.json(f"{LEGIS}/processo", {"codigoParlamentarAutor": s["id"], "dataInicioApresentacao": INICIO_LEGISLATURA,
                                             "dataFimApresentacao": hoje}) or []
        tipos, primeiro, lista, leis = collections.Counter(), collections.Counter(), [], 0
        for p in lst:
            ident = p.get("identificacao") or ""
            sigla = ident.split(" ")[0]
            autoria = p.get("autoria") or ""
            prim = chave_nome(s["nome"]) in chave_nome(autoria.split(",")[0])
            tipos[sigla] += 1
            if prim:
                primeiro[sigla] += 1
            sit = p.get("situacaoAtual") or ""
            if sigla in TIPOS_LISTA:
                if prim and ("NORMA" in sit.upper() or "SANCIONADA" in sit.upper() or "PROMULGADA" in sit.upper()):
                    leis += 1
                lista.append({"id": p.get("id"), "t": sigla, "ident": ident, "d": p.get("dataApresentacao"),
                              "e": (p.get("ementa") or "")[:280], "s": sit.replace("_", " ").title(),
                              "tram": p.get("tramitando"), "u": p.get("urlDocumento"), "p": 1 if prim else 0})
        lista.sort(key=lambda x: x["d"] or "", reverse=True)
        por[s["id"]] = {"porTipo": dict(tipos), "primeiroAutor": dict(primeiro), "viraramLei": leis, "lista": lista}
    return por


def votos(cli, ids):
    por = collections.defaultdict(list)
    votacoes = {}
    hoje = datetime.date.today()
    for ano in ANOS_LEGISLATURA:
        ini = max(datetime.date(ano, 1, 1), datetime.date.fromisoformat(INICIO_LEGISLATURA))
        fim = min(datetime.date(ano, 12, 31), hoje)
        if ini > fim:
            continue
        # A API aceita intervalos curtos com folga; por trimestre fica leve.
        d = ini
        while d <= fim:
            ate = min(fim, (d.replace(day=1) + datetime.timedelta(days=95)).replace(day=1) - datetime.timedelta(days=1))
            for v in cli.json(f"{LEGIS}/votacao", {"dataInicio": d.isoformat(), "dataFim": ate.isoformat()}) or []:
                vid = str(v.get("codigoSessaoVotacao"))
                vts = v.get("votos") or []
                if not vts:
                    continue
                cont = collections.Counter(x.get("siglaVotoParlamentar") for x in vts)
                votacoes[vid] = {"d": v.get("dataSessao"), "ident": v.get("identificacao"), "desc": (v.get("descricaoVotacao") or "")[:400],
                                 "e": (v.get("ementa") or "")[:300], "res": v.get("resultadoVotacao"), "secreta": v.get("votacaoSecreta") == "S",
                                 "sim": cont.get("Sim", 0), "nao": cont.get("Não", 0)}
                for x in vts:
                    c = x.get("codigoParlamentar")
                    if c in ids:
                        por[c].append([vid, x.get("siglaVotoParlamentar") or x.get("descricaoVotoParlamentar")])
            d = ate + datetime.timedelta(days=1)
    log(f"  {len(votacoes)} votações nominais no Senado")
    return por, votacoes


def ceaps(cli, ids):
    por = collections.defaultdict(lambda: {"anos": collections.Counter(), "cat": collections.Counter(), "forn": collections.Counter(), "docs": []})
    for ano in ANOS_LEGISLATURA:
        for x in cli.json(f"{ADM}/senadores/despesas_ceaps/{ano}") or []:
            c = x.get("codSenador")
            if c not in ids:
                continue
            v = num(x.get("valorReembolsado"))
            reg = por[c]
            reg["anos"][ano] += v
            reg["cat"][x.get("tipoDespesa") or "?"] += v
            reg["forn"][f"{x.get('fornecedor')} | {x.get('cpfCnpj')}"] += v
            reg["docs"].append([x.get("data") or "", x.get("tipoDespesa"), x.get("fornecedor"), r2(v), (x.get("detalhamento") or "")[:160]])
    for reg in por.values():
        reg["docs"].sort(key=lambda d: d[0], reverse=True)
    return por


def mes_folha(cli):
    hoje = datetime.date.today()
    for atraso in range(1, 5):
        ref = (hoje.replace(day=1) - datetime.timedelta(days=28 * atraso)).replace(day=1)
        d = cli.json(f"{ADM}/servidores/remuneracoes/{ref.year}/{ref.month}", ok404=True)
        if d:
            return ref, d
    return None, []


def folha(cli):
    """Folha nominal do Senado: todos os servidores com cargo, lotação e quanto receberam."""
    # A folha e o cadastro usam números internos diferentes; o elo entre os dois é o nome.
    servidores = {}
    ordem = {"ATIVO": 0, "APOSENTADO": 1, "DESLIGADO": 2}
    for s in cli.json(f"{ADM}/servidores/servidores") or []:
        k = chave_nome(s.get("nome"))
        atual = servidores.get(k)
        if not atual or ordem.get(s.get("situacao"), 3) < ordem.get(atual.get("situacao"), 3):
            servidores[k] = s
    ref, rem = mes_folha(cli)
    pessoas = {}
    for r in rem:
        seq = chave_nome(r.get("nome"))
        p = pessoas.setdefault(seq, {"bruto": 0.0, "liquido": 0.0, "indeniz": 0.0, "nome": (r.get("nome") or "").strip()})
        p["bruto"] += sum(num(r.get(k)) for k in CAMPOS_BRUTO)
        p["liquido"] += num(r.get("remuneracao_liquida"))
        p["indeniz"] += num(r.get("vantagens_indenizatorias")) + num(r.get("auxilios")) + num(r.get("diarias"))
    lista = []
    for seq, p in pessoas.items():
        s = servidores.get(seq) or {}
        lot = s.get("lotacao") or {}
        if s.get("situacao") == "APOSENTADO" and not lot.get("nome"):
            lot = {"nome": "Aposentados", "sigla": ""}
        lista.append({"seq": seq, "nome": p["nome"].title(), "vinculo": s.get("vinculo"), "situacao": s.get("situacao"),
                      "cargo": (s.get("cargo") or {}).get("nome") or (s.get("categoria") or {}).get("nome"),
                      "funcao": (s.get("funcao") or {}).get("nome"), "lotacao": lot.get("nome"), "siglaLot": lot.get("sigla"),
                      "bruto": r2(p["bruto"]), "liquido": r2(p["liquido"]), "indeniz": r2(p["indeniz"])})
    lista.sort(key=lambda x: -x["bruto"])
    return (ref.strftime("%Y-%m") if ref else None), lista


def terceirizados(cli):
    lst = cli.json(f"{ADM}/contratacoes/terceirizados") or []
    ativos = [x for x in lst if (x.get("situacao") or "").lower() == "ativo"]
    emp = collections.Counter(x.get("empresa") for x in ativos)
    lot = collections.Counter((x.get("lotacao") or {}).get("nome") for x in ativos)
    return {"total": len(ativos), "porEmpresa": emp.most_common(), "porLotacao": lot.most_common(60),
            "pessoas": [[x.get("nome"), x.get("empresa"), (x.get("lotacao") or {}).get("nome")] for x in ativos]}


def coletar():
    cli = Cliente()
    log("Senado: senadores")
    sen = senadores(cli)
    ids = {s["id"] for s in sen}
    log("Senado: matérias")
    mats = materias(cli, sen)
    log("Senado: votações")
    vts, votacoes = votos(cli, ids)
    log("Senado: CEAPS")
    cps = ceaps(cli, ids)
    log("Senado: folha nominal")
    mes, fl = folha(cli)
    log("Senado: terceirizados")
    terc = terceirizados(cli)

    total_vot = len(votacoes)
    ausente = {"NCom", "AUS"}
    afastado = {"LS", "LP", "LAP", "LA", "LG", "LC", "MIS", "AP", "REP", "NA", "SV"}
    resumo = []
    por_lotacao = collections.defaultdict(list)
    for p in fl:
        if p["situacao"] == "ATIVO" or p["vinculo"] in ("COMISSIONADO", "PARLAMENTAR"):
            por_lotacao[chave_nome(p["lotacao"] or "")].append(p)
    for s in sen:
        k = chave_nome(s["nome"])
        equipe, salario = [], None
        for lot, pessoas in por_lotacao.items():
            if ("SENADOR " + k) in lot or ("SENADORA " + k) in lot:
                for p in pessoas:
                    if p["vinculo"] == "PARLAMENTAR":
                        salario = p
                    else:
                        equipe.append(p)
        if salario is None:
            alvo = chave_nome(s["nomeCivil"] or s["nome"])
            salario = next((p for p in fl if p["vinculo"] == "PARLAMENTAR" and chave_nome(p["nome"]) == alvo), None)
        equipe.sort(key=lambda p: -p["bruto"])
        m = mats.get(s["id"], {})
        vv = vts.get(s["id"], [])
        c = cps.get(s["id"])
        detalhe = dict(s)
        detalhe.update({
            "proposicoes": m, "votos": {"contagem": dict(collections.Counter(v for _, v in vv)), "lista": vv},
            "cota": None if not c else {"porAno": {str(k2): r2(v) for k2, v in c["anos"].items()},
                                        "porCategoria": {k2: r2(v) for k2, v in c["cat"].most_common()},
                                        "fornecedores": [[k2, r2(v)] for k2, v in c["forn"].most_common(25)],
                                        "documentos": c["docs"][:120]},
            "gabineteEquipe": [{"nome": p["nome"], "cargo": p["cargo"], "funcao": p["funcao"], "lotacao": p["lotacao"],
                                "bruto": p["bruto"], "liquido": p["liquido"], "indeniz": p["indeniz"]} for p in equipe],
            "salarioPago": salario and {"bruto": salario["bruto"], "liquido": salario["liquido"], "indeniz": salario["indeniz"], "mes": mes},
            "salario": 46366.19,
        })
        gravar(f"senado/sen/{s['id']}.json", detalhe)
        resumo.append({"id": s["id"], "nome": s["nome"], "partido": s["partido"], "uf": s["uf"], "foto": s["foto"], "sexo": s["sexo"],
                       "props": sum((m.get("porTipo") or {}).values()), "pl": sum(v for k2, v in (m.get("primeiroAutor") or {}).items() if k2 in TIPOS_LISTA),
                       "leis": m.get("viraramLei", 0), "votos": len(vv),
                       "pres": round(100 * sum(1 for _, v in vv if v not in ausente | afastado) / len(vv), 1) if vv else None,
                       "faltas": sum(1 for _, v in vv if v in ausente),
                       "cota": r2(sum(c["anos"].values())) if c else 0, "cotaAno": r2(c["anos"].get(ANOS_LEGISLATURA[-1], 0)) if c else 0,
                       "equipe": len(equipe), "folhaGab": r2(sum(p["bruto"] for p in equipe)),
                       "fim": s["fimMandato"]})
    gravar("senado/senadores.json", resumo)
    gravar("senado/votacoes.json", votacoes)
    gravar("senado/folha.json", {"mes": mes, "pessoas": [[p["nome"], p["vinculo"], p["situacao"], p["cargo"], p["funcao"], p["lotacao"], p["bruto"], p["liquido"], p["indeniz"]] for p in fl]})
    gravar("senado/terceirizados.json", terc)
    grupos = collections.defaultdict(lambda: {"n": 0, "bruto": 0.0})
    for p in fl:
        g = grupos[f"{p['vinculo']} {p['situacao'] or ''}".strip()]
        g["n"] += 1
        g["bruto"] += p["bruto"]
    gravar("senado/info.json", {"mesFolha": mes, "votacoes": total_vot, "folhaTotal": r2(sum(p["bruto"] for p in fl)),
                                "pessoasNaFolha": len(fl), "grupos": {k: {"n": v["n"], "bruto": r2(v["bruto"])} for k, v in grupos.items()},
                                "terceirizados": terc["total"]})
    log(f"Senado pronto: {len(resumo)} senadores, folha de {mes} com {len(fl)} pessoas")
    return resumo


if __name__ == "__main__":
    coletar()
