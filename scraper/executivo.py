"""Poder Executivo federal: folha nominal de servidores civis (SIAPE) e militares, do Portal da Transparência.
Cada órgão ganha um arquivo com todas as pessoas, cargo, função e quanto receberam no mês."""
import collections
import datetime
import zipfile

from base import Cliente, gravar, linhas_csv, log, num, r2

BASE = "https://portaldatransparencia.gov.br/download-de-dados/servidores/{mes}_{tipo}"
TIPOS = [("Servidores_SIAPE", "Civis (SIAPE)"), ("Militares", "Militares")]

# Salário do mês: remuneração básica menos o abate-teto. Extras: 13º, férias e eventuais (atrasados etc.),
# que inflam alguns meses (o 13º cai em junho/novembro/dezembro) e não dizem quanto a pessoa ganha.
COLS_MENSAL = ("REMUNERAÇÃO BÁSICA BRUTA (R$)", "ABATE-TETO (R$)")
COLS_EXTRA = ("GRATIFICAÇÃO NATALINA (R$)", "ABATE-TETO DA GRATIFICAÇÃO NATALINA (R$)", "FÉRIAS (R$)", "OUTRAS REMUNERAÇÕES EVENTUAIS (R$)")
FAIXAS = [0, 3000, 5000, 10000, 15000, 20000, 30000, 46366.19, 60000, 100000]


def baixar_mes(cli, tipo):
    hoje = datetime.date.today().replace(day=1)
    for atraso in range(1, 5):
        ref = hoje
        for _ in range(atraso):
            ref = (ref - datetime.timedelta(days=1)).replace(day=1)
        mes = ref.strftime("%Y%m")
        try:
            arq = cli.baixar(BASE.format(mes=mes, tipo=tipo), nome=f"{mes}_{tipo}.zip", max_idade_h=24 * 7)
            zipfile.ZipFile(arq)  # confere que veio um zip, não uma página de erro
            return mes, arq
        except Exception as e:  # noqa: BLE001
            log(f"  {tipo} {mes}: indisponível ({e})")
    return None, None


def faixa(v):
    for i in range(len(FAIXAS) - 1, -1, -1):
        if v >= FAIXAS[i]:
            return i
    return 0


def coletar():
    cli = Cliente()
    orgaos = {}
    pessoas_total = 0
    folha_total = 0.0
    extras_total = 0.0
    top = []
    cargos = collections.defaultdict(lambda: [0, 0.0, 0.0])
    sup = collections.defaultdict(lambda: [0, 0.0])
    faixas = collections.Counter()
    meses = {}
    acima_teto = 0
    for tipo, rotulo in TIPOS:
        mes, arq = baixar_mes(cli, tipo)
        if not arq:
            continue
        meses[rotulo] = mes
        nomes = zipfile.ZipFile(arq).namelist()
        cad_nome = next(n for n in nomes if n.endswith("_Cadastro.csv"))
        rem_nome = next(n for n in nomes if n.endswith("_Remuneracao.csv"))
        log(f"Executivo: lendo cadastro {tipo} ({mes})")
        cad = {}
        for x in linhas_csv(arq, encoding="latin1", membro=cad_nome):
            i = x["Id_SERVIDOR_PORTAL"]
            org = x["COD_ORG_EXERCICIO"] if x["COD_ORG_EXERCICIO"] not in ("", "-1") else x["COD_ORG_LOTACAO"]
            orgn = x["ORG_EXERCICIO"] if x["ORG_EXERCICIO"] not in ("", "Sem informação") else x["ORG_LOTACAO"]
            supn = x["ORGSUP_EXERCICIO"] if x["ORGSUP_EXERCICIO"] not in ("", "Sem informação") else x["ORGSUP_LOTACAO"]
            cargo = x["DESCRICAO_CARGO"] if x["DESCRICAO_CARGO"] not in ("", "Sem informação") else ""
            funcao = x["FUNCAO"] if x["FUNCAO"] not in ("", "Sem informação") else ""
            if tipo == "Militares" and not cargo:
                cargo = x.get("DESCRICAO_CARGO") or "Militar"
            atual = cad.get(i)
            if atual:
                # Mesma pessoa em mais de uma linha (cargo efetivo + função): junta as informações.
                c0, f0, o0, on0, s0, uf0, sit0 = atual
                cad[i] = (c0 or cargo, f0 or funcao, o0, on0, s0, uf0, sit0)
            else:
                cad[i] = (cargo, funcao, org, orgn, supn, x["UF_EXERCICIO"], x["SITUACAO_VINCULO"])
        log(f"  {len(cad)} pessoas no cadastro; lendo remuneração")
        for x in linhas_csv(arq, encoding="latin1", membro=rem_nome):
            i = x["Id_SERVIDOR_PORTAL"]
            c = cad.get(i)
            if not c:
                continue
            bruto = sum(num(x[k]) for k in COLS_MENSAL if k in x)
            extra = sum(num(x[k]) for k in COLS_EXTRA if k in x)
            liquido = num(x.get("REMUNERAÇÃO APÓS DEDUÇÕES OBRIGATÓRIAS (R$)"))
            indeniz = num(x.get("TOTAL DE VERBAS INDENIZATÓRIAS (R$)(*)"))
            cargo, funcao, org, orgn, supn, uf, sit = c
            o = orgaos.get(org)
            if not o:
                o = orgaos[org] = {"cod": org, "nome": orgn, "sup": supn, "tipo": rotulo, "pessoas": []}
            o["pessoas"].append([x["NOME"].title(), cargo.title(), funcao.title(), uf, r2(bruto), r2(liquido), r2(indeniz), sit.title(), r2(extra)])
            pessoas_total += 1
            folha_total += bruto
            extras_total += extra
            cg = cargos[cargo.title() or "Sem cargo"]
            cg[0] += 1
            cg[1] += bruto
            cg[2] = max(cg[2], bruto)
            s = sup[supn]
            s[0] += 1
            s[1] += bruto
            faixas[faixa(bruto)] += 1
            if bruto > 46366.19:
                acima_teto += 1
            top.append((bruto, x["NOME"].title(), cargo.title(), funcao.title(), orgn, r2(liquido)))
            if len(top) > 4000:
                top.sort(reverse=True)
                del top[1000:]
        del cad
    top.sort(reverse=True)

    lista = []
    for o in orgaos.values():
        ps = o.pop("pessoas")
        ps.sort(key=lambda p: -p[4])
        total = sum(p[4] for p in ps)
        brutos = sorted(p[4] for p in ps)
        mediana = brutos[len(brutos) // 2] if brutos else 0
        gravar(f"executivo/orgao/{o['cod']}.json", {**o, "colunas": ["nome", "cargo", "funcao", "uf", "mensal", "liquido", "indenizatorias", "situacao", "extras"], "pessoas": ps})
        lista.append({**o, "n": len(ps), "folha": r2(total), "media": r2(total / len(ps)) if ps else 0, "mediana": mediana,
                      "max": ps[0][4] if ps else 0})
    lista.sort(key=lambda o: -o["folha"])
    gravar("executivo/orgaos.json", lista)
    gravar("executivo/resumo.json", {
        "meses": meses, "pessoas": pessoas_total, "folha": r2(folha_total), "extras": r2(extras_total), "acimaTeto": acima_teto,
        "porOrgaoSuperior": sorted(([k, v[0], r2(v[1])] for k, v in sup.items()), key=lambda r: -r[2]),
        "faixas": [[FAIXAS[i], faixas.get(i, 0)] for i in range(len(FAIXAS))],
        "cargos": sorted(([k, v[0], r2(v[1] / v[0]), r2(v[2])] for k, v in cargos.items() if v[0] >= 5), key=lambda r: -r[1])[:400],
        "maiores": [[t[1], t[2], t[3], t[4], r2(t[0]), t[5]] for t in top[:1000]],
    })
    log(f"Executivo pronto: {pessoas_total} pessoas em {len(lista)} órgãos")
    return lista


if __name__ == "__main__":
    coletar()
