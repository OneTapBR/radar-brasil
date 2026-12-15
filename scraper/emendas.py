"""Emendas parlamentares (Portal da Transparência / CGU): quanto cada parlamentar indicou,
quanto foi empenhado, liquidado e pago, o que ficou em restos a pagar e o prazo legal desse saldo."""
import collections

from base import Cliente, chave_nome, gravar, linhas_csv, log, num, r2, slug

URL = "https://portaldatransparencia.gov.br/download-de-dados/emendas-parlamentares/UNICO"
ANO_LISTA = 2019  # emendas listadas uma a uma a partir deste ano; os totais cobrem tudo


def situacao(e):
    pago = e["pago"] + e["rpPago"]
    if e["emp"] <= 0 and pago <= 0:
        return "Não empenhada"
    if pago >= e["emp"] * 0.999 and e["emp"] > 0:
        return "Paga"
    if pago > 0:
        return "Paga em parte"
    return "Empenhada, não paga"


def prazo(e):
    """Restos a pagar não processados ficam bloqueados em 30/6 do segundo ano após a inscrição
    e são cancelados em 31/12 se não forem liquidados (Decreto 93.872/1986, art. 68)."""
    saldo = e["emp"] - e["pago"] - e["rpPago"] - e["rpCanc"]
    if saldo <= 1:
        return None, 0
    ano = int(e["ano"])
    return f"{ano + 2}-06-30", r2(saldo)


def coletar():
    cli = Cliente()
    arq = cli.baixar(URL, nome="EmendasParlamentares.zip")
    emendas = {}
    for x in linhas_csv(arq, encoding="latin1", membro="EmendasParlamentares.csv"):
        cod = x["Código da Emenda"]
        if cod in ("Sem informação", ""):
            cod = f"{x['Ano da Emenda']}-{x['Número da emenda']}-{x['Nome do Autor da Emenda']}-{x['Código Ação']}-{x['Código Município IBGE']}"
        e = emendas.get(cod)
        if not e:
            e = emendas[cod] = {"cod": cod, "ano": x["Ano da Emenda"], "tipo": x["Tipo de Emenda"].replace("Emenda ", ""),
                                "autor": x["Nome do Autor da Emenda"].strip(), "num": x["Número da emenda"],
                                "local": x["Localidade de aplicação do recurso"], "uf": x["UF"], "regiao": x["Região"],
                                "funcao": x["Nome Função"], "acao": x["Nome Ação"][:160],
                                "emp": 0.0, "liq": 0.0, "pago": 0.0, "rpInsc": 0.0, "rpCanc": 0.0, "rpPago": 0.0}
        e["emp"] += num(x["Valor Empenhado"])
        e["liq"] += num(x["Valor Liquidado"])
        e["pago"] += num(x["Valor Pago"])
        e["rpInsc"] += num(x["Valor Restos A Pagar Inscritos"])
        e["rpCanc"] += num(x["Valor Restos A Pagar Cancelados"])
        e["rpPago"] += num(x["Valor Restos A Pagar Pagos"])
    log(f"  {len(emendas)} emendas")

    por_autor = collections.defaultdict(list)
    anos = collections.defaultdict(lambda: collections.Counter())
    tipos = collections.defaultdict(lambda: collections.Counter())
    ufs = collections.defaultdict(lambda: collections.Counter())
    funcoes = collections.Counter()
    situacoes = collections.Counter()
    for e in emendas.values():
        e["sit"] = situacao(e)
        e["prazo"], e["saldo"] = prazo(e)
        por_autor[e["autor"]].append(e)
        for k in ("emp", "pago", "rpPago", "liq"):
            anos[e["ano"]][k] += e[k]
            tipos[e["tipo"]][k] += e[k]
        anos[e["ano"]]["n"] += 1
        tipos[e["tipo"]]["n"] += 1
        uf = e["uf"] or "Sem UF"
        ufs[uf]["emp"] += e["emp"]
        ufs[uf]["pago"] += e["pago"] + e["rpPago"]
        ufs[uf]["n"] += 1
        funcoes[e["funcao"]] += e["emp"]
        situacoes[e["sit"]] += 1

    autores = []
    usados = collections.Counter()
    for autor, lst in sorted(por_autor.items(), key=lambda kv: -sum(e["emp"] for e in kv[1])):
        emp = sum(e["emp"] for e in lst)
        pago = sum(e["pago"] + e["rpPago"] for e in lst)
        saldo = sum(e["saldo"] for e in lst)
        anos_a = collections.defaultdict(lambda: [0.0, 0.0])
        for e in lst:
            anos_a[e["ano"]][0] += e["emp"]
            anos_a[e["ano"]][1] += e["pago"] + e["rpPago"]
        s = slug(autor) or "sem-autor"
        usados[s] += 1
        if usados[s] > 1:
            s = f"{s}-{usados[s]}"
        lista = sorted((e for e in lst if int(e["ano"]) >= ANO_LISTA), key=lambda e: (e["ano"], e["emp"]), reverse=True)
        gravar(f"emendas/autor/{s}.json", {
            "autor": autor, "chave": chave_nome(autor), "n": len(lst), "emp": r2(emp), "pago": r2(pago), "saldo": r2(saldo),
            "porAno": {a: [r2(v[0]), r2(v[1])] for a, v in sorted(anos_a.items())},
            "emendas": [[e["ano"], e["tipo"], e["num"], e["local"], e["uf"], e["funcao"], e["acao"], r2(e["emp"]), r2(e["liq"]),
                         r2(e["pago"] + e["rpPago"]), r2(e["rpCanc"]), e["sit"], e["prazo"], e["saldo"]] for e in lista],
        })
        autores.append({"autor": autor, "chave": chave_nome(autor), "slug": s, "n": len(lst), "emp": r2(emp), "pago": r2(pago),
                        "saldo": r2(saldo), "ultimoAno": max(e["ano"] for e in lst)})
    autores.sort(key=lambda a: -a["emp"])
    slug_de = {a["autor"]: a["slug"] for a in autores}
    gravar("emendas/autores.json", autores)

    # Destino por estado: para onde foi o dinheiro, cidade a cidade, e quem mandou.
    por_uf = collections.defaultdict(list)
    for e in emendas.values():
        if int(e["ano"]) >= ANO_LISTA:
            por_uf[e["uf"] or "Sem UF"].append(e)
    for uf, lst in por_uf.items():
        loc = collections.defaultdict(lambda: [0.0, 0.0, 0])
        aut = collections.defaultdict(lambda: [0.0, 0.0, 0])
        for e in lst:
            for d, k in ((loc, e["local"]), (aut, e["autor"])):
                d[k][0] += e["emp"]
                d[k][1] += e["pago"] + e["rpPago"]
                d[k][2] += 1
        gravar(f"emendas/uf/{slug(uf) or 'sem-uf'}.json", {
            "uf": uf, "desde": ANO_LISTA,
            "locais": sorted(([k, r2(v[0]), r2(v[1]), v[2]] for k, v in loc.items()), key=lambda r: -r[1])[:300],
            "autores": sorted(([k, r2(v[0]), r2(v[1]), v[2], slug_de.get(k)] for k, v in aut.items()), key=lambda r: -r[1])[:300],
        })
    gravar("emendas/resumo.json", {
        "fonte": URL, "anoLista": ANO_LISTA, "total": len(emendas),
        "porAno": {a: {k: r2(v) if k != "n" else v for k, v in c.items()} for a, c in sorted(anos.items())},
        "porTipo": {t: {k: r2(v) if k != "n" else v for k, v in c.items()} for t, c in tipos.items()},
        "porUF": {u: {k: r2(v) if k != "n" else v for k, v in c.items()} for u, c in ufs.items()},
        "porFuncao": [[k, r2(v)] for k, v in funcoes.most_common(30)], "situacoes": dict(situacoes),
        "saldoTotal": r2(sum(e["saldo"] for e in emendas.values())),
    })
    log(f"Emendas prontas: {len(autores)} autores")
    return autores


if __name__ == "__main__":
    coletar()
