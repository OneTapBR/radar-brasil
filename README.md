# Radar Brasil

**Quanto ganha e o que faz cada um no poder federal**, do presidente ao secretário de gabinete. Os dados vêm das fontes oficiais e são conferidos todo dia.

Site: https://onetapbr.github.io/radar-brasil/

## O que tem

| Seção | O que mostra | Fonte |
|---|---|---|
| **Câmara** | Os 513 deputados: salário, cada secretário parlamentar do gabinete com o salário do nível, cota parlamentar (por tipo, fornecedor e nota fiscal), proposições, cada voto nominal, presença e emendas | Dados Abertos da Câmara |
| **Senado** | Os 81 senadores: salário efetivamente pago, cada servidor do gabinete com nome e salário, CEAPS, matérias, votos e emendas. Também a folha nominal inteira do Senado e os terceirizados | Dados Abertos do Senado (legislativo e administrativo) |
| **Executivo** | Folha nominal de todos os servidores civis (SIAPE) e militares, órgão por órgão, com cargo, função, salário, 13º/extras, líquido e auxílios | Portal da Transparência (CGU) |
| **Judiciário e MP** | Contracheque de cada magistrado, promotor e procurador de 124 órgãos (STF, superiores, TRFs, TRTs, TREs, TJs, MPs, CNJ/CJF), indenizações ("penduricalhos"), quem passa do teto, série mensal por órgão | [DadosJusBr](https://dadosjusbr.org/) (API aberta) |
| **Presidência** | Cartão corporativo mês a mês (aberto × sigiloso), viagens da Presidência, viagens de ministros, folha do Palácio, MPs e projetos enviados ao Congresso com situação | Portal da Transparência + Câmara |
| **Emendas** | Cada emenda desde 2019: empenhado, liquidado, pago, restos a pagar, situação e prazo legal do saldo ("quando vence"). Totais desde 2014 por ano, tipo (incluindo emenda Pix), área e estado | Portal da Transparência (CGU) |
| **Estados** | Por UF: salário do governador, governadores eleitos em 2022 e 2026, senadores, bancada federal, deputados estaduais eleitos e emendas recebidas por cidade | TSE + fontes acima |
| **Eleições** | Votos de presidente, governadores, senadores e deputados em 2022 e 2026 | TSE |

## Como funciona

```
scraper/            o robô (Python)
  camara.py         deputados, proposições, votações, cota, gabinetes, folha consolidada
  senado.py         senadores, matérias, votações, CEAPS, folha nominal, terceirizados
  emendas.py        emendas parlamentares
  executivo.py      folha do Executivo (SIAPE + militares)
  tse.py            candidatos e votos de 2022 e 2026
  gerar.py          cruza as fontes e monta o resumo, os estados e a busca
  coletar.py        roda tudo; uma fonte fora do ar não derruba as outras
referencia/         valores fixados em lei e listas mantidas à mão (subsídios, STF, governadores)
site/               o site estático (HTML + CSS + JS, sem framework)
  dados/            JSON gerados pelo robô (só o resumo vai para o git)
.github/workflows/  atualização diária e publicação no GitHub Pages
```

O workflow `atualizar.yml` roda todo dia às 06:23 (horário de Brasília). Ele baixa os dados, gera os JSON e publica o site no GitHub Pages. Os arquivos grandes, como os do TSE e a folha do Executivo, ficam guardados no cache do Actions. Só o resumo e o histórico entram no repositório, e esse commit diário também impede que o GitHub desligue o agendamento por inatividade.

### Rodar localmente

```powershell
pip install -r scraper/requirements.txt
python scraper/coletar.py tudo          # ou: camara senado emendas executivo tse
python -m http.server 8765 --directory site
```

A primeira coleta completa baixa cerca de 1,5 GB, principalmente os arquivos do TSE, e leva uns 20 minutos.

## Limites

- **A Câmara não publica a folha com nome.** O salário de cada secretário parlamentar vem da tabela oficial do nível do cargo (SP-01 a SP-25: vencimento mais 100% de gratificação de gabinete). Auxílios não entram.
- **Terceirizados** (limpeza, copa, segurança) recebem da empresa contratada. O Senado publica o nome e a empresa, mas o salário individual não é público.
- **Judiciário:** cada órgão publica com atraso diferente; 6 MPs não têm dados abertos no DadosJusBr. Meses com média acima de R$ 250 mil por membro são erro de coleta na fonte e ficam fora das médias. Servidores (não membros) dos tribunais não estão incluídos.
- **Presidência:** a maior parte do cartão corporativo é sigilosa (segurança presidencial); só o total aparece.
- **Assembleias legislativas:** nomes e votos vêm do TSE. Gastos e projetos de cada assembleia não entram, porque são 27 sistemas diferentes.
- **Salário dos governadores:** vem de levantamento da imprensa (outubro de 2026), registrado em `referencia/governadores.json`, com as divergências anotadas.
- **Emendas ↔ parlamentar:** a ligação é feita pelo nome usado no Portal da Transparência.

## Limites do GitHub Actions

Num repositório **público**, os minutos dos runners hospedados pelo GitHub são **gratuitos e ilimitados**. Num privado do plano Free, são 2.000 minutos por mês. Cada job pode durar até 6 horas. O cache tem limite de 10 GB por repositório, e os caches antigos são apagados sozinhos. O GitHub Pages aceita sites de até 1 GB. Este projeto usa uns 200 MB de dados e de 15 a 40 minutos por dia.

Licença MIT. Os dados são públicos, das fontes citadas.
