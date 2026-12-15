import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scraper"))

from base import chave_nome, num, slug  # noqa: E402
from emendas import prazo, situacao  # noqa: E402


def test_num():
    assert num("1.234,56") == 1234.56
    assert num("-988,09") == -988.09
    assert num("1234.5") == 1234.5
    assert num("") == 0.0
    assert num(None) == 0.0
    assert num("Sem informação") == 0.0


def test_chave_nome_cruza_fontes():
    # O Portal da Transparência escreve em maiúsculas sem acento; a Câmara, com acento.
    assert chave_nome("Padre João") == chave_nome("PADRE JOAO")
    assert chave_nome("Dr. Fulano da Silva") == "FULANO DA SILVA"
    assert chave_nome("Delegado Palumbo") == "PALUMBO"


def test_slug():
    assert slug("São Paulo") == "sao-paulo"
    assert slug("COM. DA SAÚDE") == "com-da-saude"


def e(**k):
    base = {"ano": "2024", "emp": 0.0, "pago": 0.0, "rpPago": 0.0, "rpCanc": 0.0}
    base.update(k)
    return base


def test_situacao_emenda():
    assert situacao(e(emp=100, pago=100)) == "Paga"
    assert situacao(e(emp=100, pago=30, rpPago=70)) == "Paga"
    assert situacao(e(emp=100, pago=10)) == "Paga em parte"
    assert situacao(e(emp=100)) == "Empenhada, não paga"
    assert situacao(e()) == "Não empenhada"


def test_prazo_resto_a_pagar():
    assert prazo(e(emp=100, pago=100)) == (None, 0)
    data, saldo = prazo(e(ano="2025", emp=100, pago=40))
    assert data == "2027-06-30" and saldo == 60
