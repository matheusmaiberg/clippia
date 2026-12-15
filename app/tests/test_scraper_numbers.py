"""F2: parser puro de texto monetário pt-BR/en (centavos inteiros, nunca float)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.parse.numbers import (  # noqa: E402
    MoneyParseError,
    find_money_values,
    parse_money,
    parse_money_detailed,
    parse_money_range,
)


class ParseMoneyTests(unittest.TestCase):
    def test_valores_simples_ptbr_e_en(self):
        self.assertEqual(parse_money("$1,25"), 125)
        self.assertEqual(parse_money("$1.25"), 125)
        self.assertEqual(parse_money("$0,75"), 75)
        self.assertEqual(parse_money("$2"), 200)
        self.assertEqual(parse_money("$400"), 40000)
        self.assertEqual(parse_money("US$ 2,50"), 250)
        self.assertEqual(parse_money("$ 1,25"), 125)

    def test_milhar_ptbr_e_en(self):
        # "$3.352" é milhar pt-BR (ponto), não decimal en.
        self.assertEqual(parse_money("$3.352"), 335200)
        self.assertEqual(parse_money("$5,000"), 500000)
        self.assertEqual(parse_money("$1.234,56"), 123456)
        self.assertEqual(parse_money("$1,234.56"), 123456)
        self.assertEqual(parse_money("$1.234.567"), 123456700)

    def test_sufixo_k_e_m_multiplica_em_dolares(self):
        # Ruling F2: "$10,1K" = US$ 10.100,00 = 1.010.000 centavos.
        # O dispatch citava 1010 centavos; ver progresso.md (Ruling).
        self.assertEqual(parse_money("$10,1K"), 1010000)
        self.assertEqual(parse_money("$10.1K"), 1010000)
        self.assertEqual(parse_money("$1,5M"), 150000000)
        self.assertEqual(parse_money("$10,1k"), 1010000)

    def test_locale_explicito_desambigua(self):
        self.assertEqual(parse_money("$1.250", locale="en"), 125)
        self.assertEqual(parse_money("$10,100", locale="pt-BR"), 1010)
        self.assertEqual(parse_money("$3.352", locale="pt-BR"), 335200)
        self.assertEqual(parse_money("$5,000", locale="en"), 500000)

    def test_detalhado_guarda_modo_e_locale(self):
        value = parse_money_detailed("Até $1,25")
        self.assertEqual(value.cents, 125)
        self.assertEqual(value.mode, "ate")
        self.assertEqual(value.locale, "pt-BR")
        en = parse_money_detailed("$1.25")
        self.assertEqual((en.cents, en.mode, en.locale), (125, "exact", "en"))

    def test_invalido_levanta_erro_nomeado(self):
        for bad in ("", "$", "abc", "$abc", "$-5", "$1,25abc", "$1..2", "$,25", "$1,2345"):
            with self.subTest(bad=bad), self.assertRaises(MoneyParseError):
                parse_money(bad)
        with self.assertRaises(MoneyParseError) as ctx:
            parse_money("$1,2345")
        self.assertEqual(ctx.exception.code, "money_cent_exato")
        with self.assertRaises(MoneyParseError) as ctx2:
            parse_money_range("$2–$0,75")
        self.assertEqual(ctx2.exception.code, "money_range_invertido")


class ParseRangeTests(unittest.TestCase):
    def test_faixa_com_travessao(self):
        faixa = parse_money_range("$0,75–$2")
        self.assertEqual((faixa.min_cents, faixa.max_cents, faixa.mode), (75, 200, "range"))
        faixa2 = parse_money_range("$0.75 - $2.00")
        self.assertEqual((faixa2.min_cents, faixa2.max_cents), (75, 200))
        faixa3 = parse_money_range("$0,75 a $2,00")
        self.assertEqual((faixa3.min_cents, faixa3.max_cents), (75, 200))
        faixa4 = parse_money_range("$0,75-$2,00")
        self.assertEqual((faixa4.min_cents, faixa4.max_cents), (75, 200))

    def test_ate_e_exato(self):
        ate = parse_money_range("Até $1,25")
        self.assertEqual((ate.min_cents, ate.max_cents, ate.mode), (None, 125, "ate"))
        self.assertEqual(parse_money_range("Up to $1.25").mode, "ate")
        exato = parse_money_range("$1,25")
        self.assertEqual((exato.min_cents, exato.max_cents, exato.mode), (125, 125, "exact"))

    def test_encontrar_valores_no_texto(self):
        text = "Orçamento: $3.352 de $5.000 — paga até $1,25 por 1K"
        values = find_money_values(text)
        self.assertEqual([v.cents for v in values], [335200, 500000, 125])
        self.assertEqual(values[-1].mode, "ate")


if __name__ == "__main__":
    unittest.main()
