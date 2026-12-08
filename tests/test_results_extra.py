import datetime as dt
import io
import json
import sys
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import results_extra as rx      # noqa: E402

NOW = dt.datetime(2026, 12, 8, 22, 30, tzinfo=dt.timezone.utc)


def game(home, away, kick='2026-12-08T19:00:00Z'):
    return {'kickoff': kick, 'home': home, 'away': away, 'goals': None, 'score_wanted': True}


def ev(home, away, hs=2, as_=1, t='2026-12-08T19:00:00Z', status='finished'):
    return {'home_team': home, 'away_team': away, 'home_score': hs, 'away_score': as_, 'event_date': t, 'status': status}


class Loose(unittest.TestCase):
    def test_same_team_forms(self):
        self.assertTrue(rx.same_team('Chelsea U21', 'Chelsea U-21'))
        self.assertTrue(rx.same_team('Newcastle United U21', 'Newcastle Under 21'))
        self.assertTrue(rx.same_team('Bolton Wanderers', 'Bolton'))
        self.assertTrue(rx.same_team('Hertha BSC II', 'Hertha BSC B'))

    def test_categories_and_generic_words_do_not_match(self):
        self.assertFalse(rx.same_team('Chelsea U21', 'Chelsea'))
        self.assertFalse(rx.same_team('Southampton', 'Southampton Women'))
        self.assertFalse(rx.same_team('Cambridge United', 'Oxford United'))
        self.assertFalse(rx.same_team('Real Madrid', 'Madrid CFF'))

    def test_match_needs_both_teams_time_and_single_candidate(self):
        g = game('MK Dons', 'Chelsea U21')
        self.assertEqual(rx.match_loose(g, [ev('Milton Keynes Dons', 'Chelsea U-21')]), None)   # MK != Milton Keynes
        self.assertEqual(rx.match_loose(g, [ev('MK Dons', 'Chelsea U-21')]), (3, (2, 1)))
        self.assertIsNone(rx.match_loose(g, [ev('MK Dons', 'Chelsea U-21', t='2026-12-08T21:00:00Z')]))
        self.assertIsNone(rx.match_loose(g, [ev('MK Dons', 'Chelsea U-21'), ev('MK Dons FC', 'Chelsea U21', 1, 1)]))

    def test_settle_with_records_near_for_misses(self):
        st = {'games': {}}
        g = game('Huddersfield Town', 'Newcastle United U21')
        n = rx.settle_with(st, [g], [ev('Huddersfield', 'Newcastle Jets', status='finished')], 'bsd', {})
        self.assertEqual(n, 0)
        self.assertEqual(g['near']['bsd'], ['Huddersfield – Newcastle Jets (finished)'])
        n = rx.settle_with(st, [g], [ev('Huddersfield', 'Newcastle U21')], 'bsd', {})
        self.assertEqual((n, g['goals'], g['ft_match'], 'near' in g), (1, 3, 'aproximada', False))


class FakeResp(io.BytesIO):
    def __init__(self, body, remaining='50'):
        super().__init__(json.dumps(body).encode())
        self.headers = {'x-ratelimit-requests-remaining': remaining}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Highlightly(unittest.TestCase):
    def test_one_request_per_game_and_key_only_in_header(self):
        seen = []

        def opener(req, timeout):
            seen.append(req)
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(req.full_url).query))
            if q['homeTeamName'] == 'Stevenage':
                return FakeResp({'data': [{'id': 1, 'date': '2026-12-08T19:00:00.000Z', 'homeTeam': {'name': 'Stevenage'},
                                           'awayTeam': {'name': 'Gillingham'},
                                           'state': {'description': 'Finished', 'score': {'current': '1 - 1'}}}]})
            return FakeResp({'data': []})

        st = {'games': {'1': game('Stevenage', 'Gillingham'), '2': game('Boreham Wood', 'Sutton United')}}
        n = rx.settle_hl(st, rx.HL('SEGREDO', opener), NOW, {}, log=lambda *a: None)
        self.assertEqual(n, 1)
        self.assertEqual(st['games']['1']['goals'], 2)
        self.assertEqual(st['games']['1']['ft_source'], 'highlightly')
        self.assertTrue(all('SEGREDO' not in r.full_url and r.get_header('X-rapidapi-key') == 'SEGREDO' for r in seen))
        self.assertEqual(len(seen), 3)        # Stevenage + Boreham Wood + Boreham (sem resultados pelo nome completo)
        self.assertEqual(rx.settle_hl(st, rx.HL('SEGREDO', opener), NOW + dt.timedelta(minutes=10), {}, log=lambda *a: None), 0)

    def test_extra_time_does_not_count(self):
        m = {'id': 2, 'date': '2026-12-08T19:00:00Z', 'homeTeam': {'name': 'A'}, 'awayTeam': {'name': 'B'},
             'state': {'description': 'Finished after extra time', 'score': {'current': '2 - 2'}}}
        self.assertIsNone(rx.to_event(m)['home_score'])


class Identity(unittest.TestCase):
    def opener_for(self, answers, seen):
        def opener(req, timeout):
            seen.append(req)
            body = json.loads(req.data)
            text = body['messages'][1]['content']
            same = any(a in text for a in answers)
            return FakeResp({'choices': [{'message': {'content': '{"same": %s}' % ('true' if same else 'false')}}]})
        return opener

    def test_llm_confirms_single_candidate_and_never_repeats(self):
        st = {'games': {}}
        g = game('Bayern Munich', 'Slavia Prague', kick='2026-12-08T20:00:00Z')
        st['games']['1'] = g
        rx.settle_with(st, [g], [ev('Bayern Munich', 'Slavia Praha', 3, 0, t='2026-12-08T20:00:00Z'),
                                 ev('Bayern Munich II', 'Unterhaching', 1, 1, t='2026-12-08T20:00:00Z')], 'highlightly', {})
        self.assertIsNone(g['goals'])
        seen = []
        llm = rx.LLM('ACC', 'CHAVE', self.opener_for(['Slavia Praha'], seen))
        self.assertEqual(rx.settle_llm(st, llm, NOW, log=lambda *a: None), 1)
        self.assertEqual((g['goals'], g['ft_match'], g['ft_source']), (3, 'llm', 'highlightly'))
        self.assertTrue(all('CHAVE' not in r.full_url and r.get_header('Authorization') == 'Bearer CHAVE' for r in seen))
        asked = len(seen)
        g['goals'] = None
        g['near_ev'] = {'highlightly': [{'home': 'Bayern Munich', 'away': 'Slavia Praha', 'date': g['kickoff'], 'hs': 3, 'as': 0}]}
        rx.settle_llm(st, llm, NOW, log=lambda *a: None)
        self.assertEqual(len(seen), asked)                     # o mesmo par não é perguntado duas vezes

    def test_two_confirmed_candidates_or_unfinished_do_not_settle(self):
        st = {'games': {}}
        g = game('Alpha', 'Beta')
        g['near_ev'] = {'bsd': [{'home': 'Alpha', 'away': 'Beta Town', 'date': g['kickoff'], 'hs': 1, 'as': 0},
                                {'home': 'Alpha', 'away': 'Beta City', 'date': g['kickoff'], 'hs': 2, 'as': 2}],
                        'highlightly': [{'home': 'Alpha', 'away': 'Beta X', 'date': g['kickoff'], 'hs': None, 'as': None}]}
        st['games']['1'] = g
        seen = []
        n = rx.settle_llm(st, rx.LLM('A', 'K', self.opener_for(['Beta'], seen)), NOW, log=lambda *a: None)
        self.assertEqual((n, g['goals'], len(seen)), (0, None, 2))


class TwoSources(unittest.TestCase):
    def test_same_match_from_both_sources_settles(self):
        g = game('Bayern Munich', 'Slavia Prague', kick='2026-12-08T20:00:00Z')
        g['near_ev'] = {'bsd': [{'home': 'FC Bayern München', 'away': 'SK Slavia Praha', 'date': g['kickoff'], 'hs': 3, 'as': 0}],
                        'highlightly': [{'home': 'Bayern Munich', 'away': 'Slavia Praha', 'date': g['kickoff'], 'hs': 3, 'as': 0}]}
        st = {'games': {'1': g}}
        seen = []
        n = rx.settle_llm(st, rx.LLM('A', 'K', Identity().opener_for(['Slavia Praha'], seen)), NOW, log=lambda *a: None)
        self.assertEqual((n, g['goals']), (1, 3))
