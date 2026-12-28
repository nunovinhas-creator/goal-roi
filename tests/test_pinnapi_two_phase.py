"""D9: a recolha reserva os avisos do Telegram, o workflow publica, e só depois são enviados (no máximo uma vez)."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import pinnapi_live as pl  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 30, 19, 0, tzinfo=UTC)
CALADO = lambda *_: None  # noqa: E731


def state():
    """Dois jogos a 60 min do início com o Under 2,5 a cair 12 % ou mais em 24 h (cumprem o padrão em foco)."""
    iso = pl.pd.iso
    ev = lambda i: {'event_id': i, 'home': 'Casa ' + i, 'away': 'Fora', 'league': 'Liga', 'starts': iso(NOW + dt.timedelta(minutes=60)),
                    'first_seen': iso(NOW - dt.timedelta(hours=25)), 'mk': {},
                    'lines': {'2.5': [[iso(NOW - dt.timedelta(hours=25)), 1.60, 2.40], [iso(NOW - dt.timedelta(hours=1)), 1.90, 2.00]]}}
    return {'events': {'1': ev('1'), '2': ev('2')}, 'games': {}}


def claim(s, run, now=NOW):
    pl.expire_stale(s, run)
    return pl.padrao.notify(s, now, pl.claimer(s, run), pl.lines_of)


def marks(s):
    return [b['status'] for _, b in sorted(s[pl.padrao.BOX]['bets'].items())]


class TwoPhase(unittest.TestCase):
    def test_claim_does_not_send_and_marks_every_alert(self):
        s = state()
        self.assertEqual(claim(s, 'r1'), 0)
        self.assertEqual(marks(s), ['a_enviar:r1:0', 'a_enviar:r1:1'])
        self.assertEqual(len(s[pl.OUTBOX]), 2)
        claim(s, 'r1')                                           # a mesma execução outra vez: nada de novo
        self.assertEqual(len(s[pl.OUTBOX]), 2)

    def test_send_records_real_results_once(self):
        s = state()
        claim(s, 'r1')
        results, sent = iter(['entregue', 'incerta']), []
        self.assertEqual(pl.send_outbox(s, 'r1', lambda text: (sent.append(text), next(results))[1], log=CALADO), 1)
        self.assertEqual((marks(s), len(sent), s[pl.OUTBOX]), (['entregue', 'incerta'], 2, []))
        self.assertIn('Casa 1', sent[0])
        claim(s, 'r2', NOW + dt.timedelta(minutes=20))           # nenhuma volta a sair, nem a incerta
        self.assertEqual(s[pl.OUTBOX], [])

    def test_reservation_from_a_crashed_run_is_never_resent(self):
        s = state()
        claim(s, 'r1')                                           # publicada; a máquina morreu antes de enviar
        sent = []
        pl.send_outbox(s, 'r2', lambda text: sent.append(text) or 'entregue', log=CALADO)
        self.assertEqual((sent, marks(s)), ([], ['incerta', 'incerta']))

    def test_next_claim_expires_old_reservations_first(self):
        s = state()
        claim(s, 'r1')
        self.assertEqual(pl.expire_stale(s, 'r2'), 2)
        self.assertEqual((s[pl.OUTBOX], marks(s)), ([], ['incerta', 'incerta']))

    def test_failed_alert_is_retried_next_run(self):
        s = state()
        claim(s, 'r1')
        pl.send_outbox(s, 'r1', lambda text: 'falhou', log=CALADO)
        self.assertEqual(marks(s), ['falhou', 'falhou'])
        claim(s, 'r2', NOW + dt.timedelta(minutes=20))
        self.assertEqual(len(s[pl.OUTBOX]), 2)


if __name__ == '__main__':
    unittest.main()
