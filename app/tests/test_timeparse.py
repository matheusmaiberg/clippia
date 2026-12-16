"""Datas: tabela de equivalência dos consumidores migrados para core.timeparse.

Espelha o comportamento ANTERIOR de cada chamador (Z / offset -03:00 / naive /
inválido-vazio), exceto `campaign/cli`, cuja preservação do offset existente é
correcção nomeada (o antigo `.replace(tzinfo=tz)` sobrescrevia offsets).
"""
import importlib.util
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.timeparse import fmt_z, is_stale, lock_fresh, parse_iso  # noqa: E402

Z = "2026-12-15T12:00:00Z"
OFF = "2026-12-15T12:00:00-03:00"
NAIVE = "2026-12-15T12:00:00"
UTC12 = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


class ParseIsoTabela(unittest.TestCase):
    def test_z_e_offset_preservam_instante(self):
        self.assertEqual(parse_iso(Z), UTC12)
        self.assertEqual(parse_iso(OFF).utcoffset(), timedelta(hours=-3))
        self.assertEqual(parse_iso(OFF).astimezone(timezone.utc), datetime(2026, 12, 15, 15, tzinfo=timezone.utc))

    def test_naive_por_politica(self):
        self.assertEqual(parse_iso(NAIVE, naive="utc"), UTC12)
        local = parse_iso(NAIVE, naive="local")
        self.assertIsNotNone(local.tzinfo)
        self.assertEqual(local.replace(tzinfo=None), datetime(2026, 12, 15, 12, 0))
        self.assertEqual(local, datetime(2026, 12, 15, 12, 0).astimezone())
        self.assertIsNone(parse_iso(NAIVE, naive="reject"))
        self.assertEqual(parse_iso(Z, naive="reject"), UTC12)

    def test_vazio_invalido_nao_texto(self):
        for raw in ("", "   ", None, "lixo", "2026-13-01T00:00:00", 123):
            self.assertIsNone(parse_iso(raw), raw)

    def test_fmt_z(self):
        self.assertEqual(fmt_z(UTC12), "2026-12-15T12:00:00Z")
        self.assertEqual(fmt_z(parse_iso(OFF)), "2026-12-15T15:00:00Z")
        self.assertEqual(fmt_z(datetime(2026, 12, 15, 12, 0)), "2026-12-15T12:00:00Z")


class ContentRewardsParseDt(unittest.TestCase):
    """API pública do PR #30 intacta: naive->UTC, sempre devolve UTC."""

    def test_tabela(self):
        from factories.campaign.contentrewards import parse_dt
        self.assertEqual(parse_dt(Z), UTC12)
        self.assertEqual(parse_dt(OFF), datetime(2026, 12, 15, 15, tzinfo=timezone.utc))
        self.assertEqual(parse_dt(NAIVE), UTC12)
        for raw in ("", None, "lixo"):
            self.assertIsNone(parse_dt(raw), raw)


class PostsendQuando(unittest.TestCase):
    def test_tabela(self):
        from factories.campaign.postsend import _quando
        self.assertEqual(_quando(Z), "2026-12-15T12:00:00.000Z")
        self.assertEqual(_quando(OFF), "2026-12-15T15:00:00.000Z")
        self.assertEqual(_quando(NAIVE), "2026-12-15T12:00:00.000Z")
        with self.assertRaises(ValueError):
            _quando("lixo")


class TrackingValidaFormato(unittest.TestCase):
    """Aceita naive (só valida o formato), como antes."""

    def _erros(self, dtpost):
        from factories.campaign.models import ClipEntry, GlobalConfig, PlatformPost, TrackingData
        from factories.campaign.tracking import TrackingFile
        tf = TrackingFile.__new__(TrackingFile)
        tf.data = TrackingData(
            global_config=GlobalConfig(campanha="c", influenciador="i", criado_em="2026-01-01", atualizado_em="2026-01-01"),
            clips=[ClipEntry(clip_id="C01", titulo="t", publicacoes=[
                PlatformPost(plataforma="youtube", status="posted", url_post="u", datetime_post=dtpost)])],
        )
        return tf.validate()

    def test_tabela(self):
        for ok in (Z, OFF, NAIVE):
            erros = [e for e in self._erros(ok) if "datetime_post formato" in e]
            self.assertEqual(erros, [], ok)
        erros = [e for e in self._erros("lixo") if "datetime_post formato" in e]
        self.assertEqual(len(erros), 1)


@unittest.skipUnless(importlib.util.find_spec("icalendar"), "icalendar ausente (CI mínimo)")
class IcsNaiveLocal(unittest.TestCase):
    def test_primeiro_post_e_evento_naive_local(self):
        from factories.campaign.ics_generator import _find_first_post, _make_publication_event
        from factories.campaign.models import ClipEntry, GlobalConfig, PlatformPost

        def clip(dt):
            return ClipEntry(clip_id="C01", titulo="t", publicacoes=[
                PlatformPost(plataforma="youtube", status="posted", url_post="u", datetime_post=dt, seq=1)])

        data = type("D", (), {"clips": [clip(NAIVE)]})()
        achado = _find_first_post(data)
        self.assertIsNotNone(achado)
        esperado = datetime(2026, 12, 15, 12, 0).astimezone().astimezone(timezone.utc)
        ev = _make_publication_event(achado[0], achado[1], GlobalConfig(
            campanha="c", influenciador="i", criado_em="2026-01-01", atualizado_em="2026-01-01"))
        self.assertEqual(ev.get("dtstart").dt, esperado)


class CampaignCliPreservaOffsetCorrecao(unittest.TestCase):
    """CORRECÇÃO nomeada: offset existente NÃO é sobrescrito pelo --tz."""

    def _dtpost(self, raw):
        from factories.campaign.cli import _datetime_post
        return _datetime_post(raw, "America/Sao_Paulo")

    def test_offset_preservado(self):
        # Antes: .replace(tzinfo=tz) sobrescrevia -03:00 pelo tz do --tz.
        self.assertEqual(self._dtpost(OFF), OFF)
        self.assertEqual(self._dtpost("2026-12-15T12:00:00+05:00"), "2026-12-15T12:00:00+05:00")

    def test_naive_recebe_tz(self):
        import zoneinfo
        try:
            zoneinfo.ZoneInfo("America/Sao_Paulo")
        except Exception:
            self.skipTest("tzdata/ZoneInfo indisponível neste ambiente")
        self.assertEqual(self._dtpost(NAIVE), "2026-12-15T12:00:00-03:00")

    def test_z_preservado(self):
        self.assertEqual(self._dtpost(Z), "2026-12-15T12:00:00+00:00")


class ScraperMomentoUnico(unittest.TestCase):
    """tick._momento e writers/index._momento: MESMA função, naive=local."""

    def test_ambos_sao_a_mesma_funcao_e_tabela(self):
        from scraper.tick import _momento as t_mom
        from scraper.writers.index import _momento as i_mom
        self.assertIs(t_mom, i_mom)
        for raw in (Z, OFF, NAIVE):
            self.assertEqual(t_mom(raw), parse_iso(raw, naive="local"), raw)
        self.assertEqual(t_mom(NAIVE).replace(tzinfo=None), datetime(2026, 12, 15, 12, 0))
        for raw in ("", "  ", None, "lixo", 123):
            self.assertIsNone(t_mom(raw), raw)


class StaleELockFresh(unittest.TestCase):
    def test_is_stale_espelha_entrada_indice(self):
        agora = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)
        self.assertTrue(is_stale(None, agora, 3.0))
        self.assertFalse(is_stale(agora - timedelta(hours=3), agora, 3.0))  # estrito >
        self.assertTrue(is_stale(agora - timedelta(hours=3, seconds=1), agora, 3.0))
        self.assertFalse(is_stale(agora + timedelta(hours=1), agora, 3.0))
        # now naive = hora local (entrada_indice)
        self.assertFalse(is_stale(agora, datetime(2026, 12, 15, 15, 0), 3.0))

    def test_lock_fresh_espelha_tick_janela_simetrica(self):
        agora = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)
        self.assertTrue(lock_fresh(None, agora, 2.0))  # ilegível: conservador
        self.assertTrue(lock_fresh(agora - timedelta(hours=2), agora, 2.0))
        self.assertFalse(lock_fresh(agora - timedelta(hours=2, seconds=1), agora, 2.0))
        self.assertTrue(lock_fresh(agora + timedelta(hours=2), agora, 2.0))
        self.assertFalse(lock_fresh(agora + timedelta(hours=3), agora, 2.0))


if __name__ == "__main__":
    unittest.main()
