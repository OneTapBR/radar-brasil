"""Cruza as fontes e monta os arquivos que o site lê primeiro: resumo geral, estados e índice de busca."""
import hashlib
import collections
import json
import os
import re
import time

from base import DADOS, RAIZ, chave_nome, gravar, ler, log, r2, referencia

UFS = {"AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá", "BA": "Bahia", "CE": "Ceará", "DF": "Distrito Federal",
       "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais", "MS": "Mato Grosso do Sul", "MT": "Mato Grosso",
       "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco", "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
       "RO": "Rondônia", "RR": "Roraima", "RS": "Rio Grande do Sul", "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo", "TO": "Tocantins"}


def casar_emendas(parlamentares, autores, nome_civil):
    """Liga cada parlamentar ao autor das emendas (o Portal usa o nome parlamentar em maiúsculas)."""
    por_chave = collections.defaultdict(list)
    for a in autores:
        por_chave[a["chave"]].append(a)
    for p in parlamentares:
        cands = por_chave.get(chave_nome(p["nome"])) or por_chave.get(chave_nome(nome_civil.get(p["id"], ""))) or []
        if len(cands) == 1 or cands:
            a = max(cands, key=lambda a: a["ultimoAno"])
            p["em"] = a["slug"]
            p["emp"] = a["emp"]
            p["pago"] = a["pago"]
            p["saldo"] = a["saldo"]


def casar_votos(parlamentares, indice, cargo):
    for p in parlamentares:
        k = f"{cargo}|{p['uf']}|{chave_nome(p['nome'])}"
        v = indice.get(k)
        if v:
            p["votos22"] = v[0]


def carregar_nomes_civis(pasta, ids):
    out = {}
    for i in ids:
        d = ler(f"{pasta}/{i}.json")
        if d:
            out[i] = d.get("nomeCivil") or ""
    return out


def gerar():
    deps = ler("camara/deputados.json", [])
    sens = ler("senado/senadores.json", [])
    autores = ler("emendas/autores.json", [])
    el22 = ler("eleicoes/2022/resumo.json", {}) or {}
    el26 = ler("eleicoes/2026/resumo.json", {}) or {}
    if autores:
        casar_emendas(deps, autores, carregar_nomes_civis("camara/dep", [d["id"] for d in deps]))
        casar_emendas(sens, autores, carregar_nomes_civis("senado/sen", [s["id"] for s in sens]))
    if el22.get("indice"):
        casar_votos(deps, el22["indice"], "depFederal")
        casar_votos(sens, el22["indice"], "senador")
    if deps:
        gravar("camara/deputados.json", deps)
    if sens:
        gravar("senado/senadores.json", sens)

    subs = referencia("subsidios.json")
    gov = referencia("governadores.json")
    jud = referencia("judiciario.json")
    camara_info = ler("camara/info.json", {}) or {}
    senado_info = ler("senado/info.json", {}) or {}
    exe = ler("executivo/resumo.json", {}) or {}
    em = ler("emendas/resumo.json", {}) or {}
    jorg = ler("judiciario/orgaos.json", []) or []
    jres = ler("judiciario/resumo.json", {}) or {}

    # Estados: tudo o que é federal, recortado por UF, mais governador e assembleia (TSE).
    em_uf = em.get("porUF", {})
    estados = []
    for uf, nome in UFS.items():
        d_uf = [d for d in deps if d["uf"] == uf and d.get("ex")]
        s_uf = [s for s in sens if s["uf"] == uf]
        e22 = (el22.get("ufs") or {}).get(uf, {})
        e26 = (el26.get("ufs") or {}).get(uf, {})
        emendas_uf = next((v for k, v in em_uf.items() if chave_nome(k) == chave_nome(nome)), {})
        reg = {"uf": uf, "nome": nome, "depFederais": len(d_uf), "senadores": len(s_uf),
               "salarioGovernador": gov["valores"].get(uf), "divergencia": gov.get("divergencias", {}).get(uf),
               "governador2022": e22.get("governador", []), "governador2026": e26.get("governador", []),
               "senadores2026": e26.get("senadores", []), "depEstaduais": e22.get("depEstadual"),
               "emendasRecebidas": emendas_uf,
               "judiciario": [{k: o.get(k) for k in ("id", "nome", "ramo", "n", "mes", "media12", "acimaTeto", "bruto")} for o in jorg if o.get("uf") == uf],
               "cotaDeputados": r2(sum(d.get("cotaAno", 0) for d in d_uf)),
               "cotaSenadores": r2(sum(s.get("cotaAno", 0) for s in s_uf))}
        estados.append(reg)
    gravar("estados.json", estados)

    # Contador: quanto custam por mês os cargos eletivos e as folhas que o robô conhece.
    folha_camara = sum(g["bruto"] for g in ((camara_info.get("folha") or {}).get("grupos") or {}).values())
    agora = time.strftime("%Y-%m-%dT%H:%M:%S-03:00", time.gmtime(time.time() - 3 * 3600))
    resumo = {
        "atualizado": agora,
        "teto": subs["teto"],
        "subsidios": subs["cargos"],
        "beneficios": subs["beneficiosParlamentares"],
        "camara": {"deputados": sum(1 for d in deps if d.get("ex")), "naLegislatura": len(deps),
                   "secretarios": camara_info.get("secretariosTotal"), "votacoes": camara_info.get("votacoesPlenario"),
                   "cotaAno": r2(sum(d.get("cotaAno", 0) for d in deps)), "cotaLeg": r2(sum(d.get("cota", 0) for d in deps)),
                   "folhaMes": r2(folha_camara), "mesFolha": (camara_info.get("folha") or {}).get("mes"),
                   "folhaGrupos": (camara_info.get("folha") or {}).get("grupos"),
                   "proposicoes": sum(d.get("props", 0) for d in deps)},
        "senado": {"senadores": len(sens), "folhaMes": senado_info.get("folhaTotal"), "mesFolha": senado_info.get("mesFolha"),
                   "pessoas": senado_info.get("pessoasNaFolha"), "terceirizados": senado_info.get("terceirizados"),
                   "grupos": senado_info.get("grupos"),
                   "cotaAno": r2(sum(s.get("cotaAno", 0) for s in sens)), "votacoes": senado_info.get("votacoes")},
        "executivo": {k: exe.get(k) for k in ("meses", "pessoas", "folha", "acimaTeto", "porOrgaoSuperior", "faixas")},
        "judiciario": {"stf": jud["ministros"], "presidente": jud["presidente"], "vagas": jud["vagas"],
                       "superiores": jud["tribunaisSuperiores"], "paineis": jud["paineis"], "subsidio": jud["subsidio"], "nota": jud["nota"],
                       **{k: jres.get(k) for k in ("membros", "bruto", "acimaTeto", "beneficios", "custo12", "orgaos", "comDados")}},
        "emendas": {k: em.get(k) for k in ("porAno", "porTipo", "situacoes", "saldoTotal", "porFuncao", "total", "anoLista")},
        "presidente2022": el22.get("presidente", [])[:6], "presidente2026": el26.get("presidente", [])[:6],
        "governadores": gov,
        "repositorio": os.environ.get("REPO_URL", "https://github.com/OneTapBR/radar-brasil"),
    }
    gravar("resumo.json", resumo)

    # Busca: um índice leve com todo mundo que tem página.
    busca = [["d", d["id"], d["nome"], d["partido"], d["uf"], d.get("ex", 0)] for d in deps]
    busca += [["s", s["id"], s["nome"], s["partido"], s["uf"], 1] for s in sens]
    busca += [["e", a["slug"], a["autor"].title(), "", "", 0] for a in autores[:3000] if a["emp"] > 0]
    busca += [["t", o["id"], o["nome"], o["ramo"], o.get("uf") or "", 1] for o in jorg]
    busca.append(["p", "", "Presidência da República", "Lula", "", 1])
    gravar("busca.json", busca)

    # Histórico diário de alguns totais (cresce devagar; é o que dá para ver mudando no tempo).
    hist = ler("historico.json", []) or []
    dia = agora[:10]
    linha = {"dia": dia, "cotaCamaraAno": resumo["camara"]["cotaAno"], "cotaSenadoAno": resumo["senado"]["cotaAno"],
             "emendasSaldo": em.get("saldoTotal"), "folhaSenado": senado_info.get("folhaTotal"), "folhaExecutivo": exe.get("folha")}
    hist = [h for h in hist if h["dia"] != dia] + [linha]
    gravar("historico.json", hist[-800:])

    # Marca a página com a data, para quem abre sem JavaScript ou compartilha o link.
    idx = RAIZ / "site" / "index.html"
    if idx.exists():
        html = idx.read_text(encoding="utf-8")
        html = re.sub(r'(<meta name="atualizado" content=")[^"]*(")', rf"\g<1>{agora}\g<2>", html)
        # Versão nos links do CSS e do JS: muda quando o código muda e obriga o celular a baixar de novo.
        for arq in ("styles.css", "app.js"):
            v = hashlib.md5((RAIZ / "site" / arq).read_bytes()).hexdigest()[:8]
            html = re.sub(rf'{re.escape(arq)}(\?v=\w+)?"', f'{arq}?v={v}"', html)
        idx.write_text(html, encoding="utf-8")
    tam = sum(p.stat().st_size for p in DADOS.rglob("*.json"))
    log(f"Gerado: {len(deps)} deputados, {len(sens)} senadores, {len(estados)} estados; dados ocupam {tam / 1e6:.1f} MB")


if __name__ == "__main__":
    gerar()
