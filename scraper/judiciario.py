"""Judiciário e Ministério Público: contracheque nominal de magistrados, ministros, promotores e procuradores
de 124 órgãos (STF, tribunais superiores, federais, do trabalho, eleitorais, militares, estaduais, MPs e
conselhos), pelo DadosJusBr, que coleta e padroniza o que cada órgão publica por exigência do CNJ."""
import collections
import csv
import datetime
import io
import zipfile

from base import Cliente, gravar, log, num, r2

API = "https://api.dadosjusbr.org/v2"
TETO = 46366.19
RAMOS = {"Superior": "Tribunais superiores", "Federal": "Justiça Federal", "Trabalho": "Justiça do Trabalho",
         "Eleitoral": "Justiça Eleitoral", "Militar": "Justiça Militar", "Estadual": "Justiça Estadual",
         "Ministério": "Ministério Público", "Conselho": "Conselhos"}


def ler_csv(z, nome):
    if nome not in z.namelist():
        return []
    return list(csv.DictReader(io.TextIOWrapper(z.open(nome), encoding="utf-8", errors="replace"), delimiter=";"))


def meses_do_orgao(cli, org):
    """Sumários mensais dos últimos dois anos, do mais recente para o mais antigo."""
    ano = datetime.date.today().year
    meses = []
    for a in (ano, ano - 1):
        meses += cli.json(f"{API}/dados/{org}/{a}", ok404=True) or []
    meses.sort(key=lambda m: (m["ano"], m["mes"]), reverse=True)
    return meses


def coletar():
    cli = Cliente(pausa=0.05)
    orgaos = cli.json(f"{API}/orgaos")
    log(f"Judiciário: {len(orgaos)} órgãos no DadosJusBr")
    lista, maiores = [], []
    rubricas_geral = collections.Counter()
    por_ramo = collections.defaultdict(lambda: {"orgaos": 0, "membros": 0, "bruto": 0.0, "acimaTeto": 0})
    for o in orgaos:
        oid = o["id_orgao"]
        try:
            meses = meses_do_orgao(cli, oid)
        except RuntimeError as e:
            log(f"  {oid}: sem resposta ({e})")
            meses = []
        com_pacote = [m for m in meses if (m.get("pacote_de_dados") or {}).get("url")]
        serie = []
        for m in sorted(meses, key=lambda m: (m["ano"], m["mes"]))[-24:]:
            s = (m.get("sumarios") or {}).get("membros_ativos") or {}
            serie.append([f"{m['ano']}-{m['mes']:02d}", s.get("quantidade", 0), r2((s.get("remuneracao_base") or {}).get("total", 0)),
                          r2((s.get("outras_remuneracoes") or {}).get("total", 0)), r2((s.get("remuneracoes") or {}).get("total", 0))])
        # Média dos últimos 12 meses: tira a distorção do 13º, das férias e dos atrasados de um mês só.
        # Mediana, não média: um mês com dado errado na fonte ou com 13º não puxa o número.
        # Média acima de R$ 250 mil por membro num mês é erro de coleta na fonte (o TJRR aparece com
        # R$ 3 milhões por juiz em 2025). Esses meses ficam marcados e fora da conta.
        limite = 250000
        for x in serie:
            x.append(1 if x[1] and (x[2] + x[3]) / x[1] > limite else 0)
        ult12 = [x for x in serie if x[1] and not x[5]][-12:]
        medias = sorted((x[2] + x[3]) / x[1] for x in ult12)
        totais = sorted(x[2] + x[3] for x in ult12)
        med = medias[len(medias) // 2] if medias else 0
        custo12 = totais[len(totais) // 2] * 12 if totais else 0
        reg = {"media12": r2(med), "custo12": r2(custo12), "meses12": len(ult12), "id": oid, "nome": o["nome"], "ramo": RAMOS.get(o["jurisdicao"], o["jurisdicao"]), "entidade": o["entidade"],
               "uf": o.get("uf") or "", "ouvidoria": o.get("ouvidoria"), "mes": None, "n": 0, "bruto": 0, "media": 0, "max": 0,
               "acimaTeto": 0, "beneficios": 0, "transparencia": None}
        if not com_pacote:
            lista.append(reg)
            gravar(f"judiciario/orgao/{oid}.json", {**reg, "serie": serie, "pessoas": [], "rubricas": []})
            continue
        ult = com_pacote[0]
        try:
            z = zipfile.ZipFile(io.BytesIO(cli.get(ult["pacote_de_dados"]["url"]).content))
        except (RuntimeError, zipfile.BadZipFile) as e:
            log(f"  {oid}: pacote indisponível ({e})")
            lista.append(reg)
            continue
        cheques = ler_csv(z, "contracheque.csv")
        itens = ler_csv(z, "remuneracao.csv")
        # Rubricas de "outras remunerações" (indenizações, auxílios, gratificações): os chamados penduricalhos.
        rub = collections.Counter()
        por_pessoa_rub = collections.defaultdict(collections.Counter)
        for i in itens:
            if i.get("tipo") == "R/O":
                v = num(i.get("valor"))
                if v and not (i.get("item") or "").strip().lstrip("-").replace(".", "").isdigit():
                    nome_rub = (i.get("item") or "?").strip()
                    rub[nome_rub] += v
                    por_pessoa_rub[i["id_contracheque"]][nome_rub] += v
        pessoas = []
        for c in cheques:
            sal, ben, desc = num(c.get("salario")), num(c.get("beneficios")), num(c.get("descontos"))
            bruto = sal + ben
            top = por_pessoa_rub.get(c.get("id_contracheque"), collections.Counter()).most_common(3)
            pessoas.append([(c.get("nome") or "").title(), (c.get("funcao") or "").title(), (c.get("local_trabalho") or "").title(),
                            r2(sal), r2(ben), r2(bruto), r2(abs(desc)), r2(num(c.get("remuneracao"))), c.get("situacao") or "",
                            "; ".join(f"{k}: {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") for k, v in top)])
        pessoas.sort(key=lambda p: -p[5])
        brutos = [p[5] for p in pessoas]
        mes = f"{ult['ano']}-{ult['mes']:02d}"
        acima = sum(1 for b in brutos if b > TETO)
        reg.update({"mes": mes, "n": len(pessoas), "bruto": r2(sum(brutos)), "media": r2(sum(brutos) / len(brutos)) if brutos else 0,
                    "max": brutos[0] if brutos else 0, "acimaTeto": acima, "beneficios": r2(sum(p[4] for p in pessoas)),
                    "transparencia": round((ult.get("indice_transparencia") or {}).get("indice_transparencia") or 0, 2)})
        gravar(f"judiciario/orgao/{oid}.json", {**reg, "serie": serie, "rubricas": [[k, r2(v)] for k, v in rub.most_common(40)],
                                                 "colunas": ["nome", "funcao", "lotacao", "salario", "beneficios", "bruto", "descontos", "liquido", "situacao", "principais"],
                                                 "pessoas": pessoas, "fonte": ult["pacote_de_dados"]["url"]})
        lista.append(reg)
        rubricas_geral.update(rub)
        rr = por_ramo[reg["ramo"]]
        rr["orgaos"] += 1
        rr["membros"] += len(pessoas)
        rr["bruto"] += sum(brutos)
        rr["acimaTeto"] += acima
        for p in pessoas[:300]:
            maiores.append([p[5], p[0], p[1], reg["nome"], oid, p[3], p[4], p[7], mes])
        log(f"  {oid}: {len(pessoas)} contracheques de {mes}")
    maiores.sort(key=lambda x: -x[0])
    lista.sort(key=lambda r: -(r["media12"] or r["media"] or 0))
    gravar("judiciario/orgaos.json", lista)
    gravar("judiciario/resumo.json", {
        "teto": TETO, "orgaos": len(lista), "comDados": sum(1 for r in lista if r["n"]),
        "membros": sum(r["n"] for r in lista), "custo12": r2(sum(r["custo12"] for r in lista)), "bruto": r2(sum(r["bruto"] for r in lista)),
        "acimaTeto": sum(r["acimaTeto"] for r in lista), "beneficios": r2(sum(r["beneficios"] for r in lista)),
        "porRamo": {k: {**v, "bruto": r2(v["bruto"])} for k, v in por_ramo.items()},
        "rubricas": [[k, r2(v)] for k, v in rubricas_geral.most_common(30)],
        "maiores": [[x[1], x[2], x[3], x[4], r2(x[5]), r2(x[6]), r2(x[0]), r2(x[7]), x[8]] for x in maiores[:1000]],
        "fonte": "https://dadosjusbr.org/",
    })
    log(f"Judiciário pronto: {sum(r['n'] for r in lista)} contracheques em {sum(1 for r in lista if r['n'])} órgãos")
    return lista


if __name__ == "__main__":
    coletar()
