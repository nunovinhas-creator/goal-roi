"""Aliases revistos a 29/11/2026 (noite): 109 nomes do bot com o mesmo clube num fornecedor, para jogos ainda pendentes.

Proposta: claude/goal-roi-sem-resultado-diagnostico-2026-11-29.md (projeto Scangoal), lista A. Fonte: near_misses de
data/results_hl.json e data/results_bsd.json com um só candidato, jogos com menos de 48 h. Ficam de fora, de propósito,
os nomes duvidosos da lista B. Só nomes; nenhum resultado foi usado. As regras de identidade não mudam.
"""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from scangoal import results_bsd
from scangoal.results_bsd import norm_team

ROOT = Path(__file__).resolve().parents[1]
ALIASES_FILE = ROOT / 'data' / 'team_aliases.json'

REVIEWED = {
    "AC Savoia 1908": [
        "Savoia 1908"
    ],
    "AJ Auxerre": [
        "Auxerre"
    ],
    "AL Zawraa SC": [
        "Al Zawra'a"
    ],
    "AVS": [
        "AVS - Futebol SAD"
    ],
    "Amedspor": [
        "Amed"
    ],
    "Arabe Unido": [
        "CD Arabe Unido"
    ],
    "Aris Salonika": [
        "Aris Thessaloniki"
    ],
    "Athletic Bilbao": [
        "Athletic Club"
    ],
    "Atletico Bucaramanga": [
        "Bucaramanga"
    ],
    "Atromitos": [
        "APS Atromitos Athinon"
    ],
    "Ballymena": [
        "Ballymena United"
    ],
    "Bayer 04 Leverkusen": [
        "Bayer Leverkusen"
    ],
    "Bodrumspor": [
        "BB Bodrumspor",
        "Bodrum FK"
    ],
    "Burgos": [
        "Burgos Club de Fútbol"
    ],
    "CD Castellon": [
        "Castellón"
    ],
    "Cambuur Leeuwarden": [
        "Cambuur",
        "SC Cambuur"
    ],
    "Cardiff City": [
        "Cardiff"
    ],
    "Celta Vigo": [
        "Celta de Vigo"
    ],
    "Club Brugge": [
        "Club Brugge KV"
    ],
    "Club Nacional Asuncion": [
        "Nacional Asunción"
    ],
    "Cologne": [
        "FC Koln"
    ],
    "Daejeon Citizen": [
        "Daejeon Hana Citizen"
    ],
    "Dynamo Makhachkala": [
        "Makhachkala"
    ],
    "Eldense": [
        "CD Eldense"
    ],
    "Erzurumspor FK": [
        "Erzurum BB"
    ],
    "Estudiantes LP": [
        "Estudiantes de La Plata"
    ],
    "FC Copenhagen": [
        "FC København"
    ],
    "Fluminense RJ": [
        "Fluminense"
    ],
    "Gazisehir Gaziantep": [
        "Gaziantep FK"
    ],
    "Grasshopper": [
        "Grasshopper Club Zürich"
    ],
    "Greuther Furth": [
        "SpVgg Greuther Fürth"
    ],
    "Hajduk Split": [
        "HNK Hajduk Split"
    ],
    "Halifax": [
        "FC Halifax Town"
    ],
    "Hamburg": [
        "Hamburger SV"
    ],
    "Hammarby": [
        "Hammarby FF",
        "Hammarby IF"
    ],
    "Hartberg": [
        "TSV Hartberg"
    ],
    "Hearts": [
        "Heart of Midlothian"
    ],
    "Hoffenheim": [
        "1899 Hoffenheim",
        "TSG Hoffenheim"
    ],
    "Hokkaido Consadole Sapporo": [
        "Consadole Sapporo"
    ],
    "Horsens": [
        "AC Horsens"
    ],
    "Hull": [
        "Hull City"
    ],
    "Inter Milan": [
        "Inter"
    ],
    "Jeju": [
        "Jeju United FC",
        "Jeju SK"
    ],
    "KS Wieczysta Krakow": [
        "Wieczysta Kraków"
    ],
    "Karlsruhe": [
        "Karlsruher SC"
    ],
    "Kashiwa": [
        "Kashiwa Reysol"
    ],
    "Kifisias": [
        "Kifisia"
    ],
    "Kobe": [
        "Vissel Kobe"
    ],
    "Kristiansund": [
        "Kristiansund BK"
    ],
    "Kryliya Sovetov": [
        "Krylya Sovetov"
    ],
    "Las Palmas": [
        "UD Las Palmas"
    ],
    "Le Havre": [
        "LE Havre AC"
    ],
    "Levadiakos": [
        "APO Levadiakos"
    ],
    "Limianos": [
        "AD Os Limianos"
    ],
    "Lincoln": [
        "Lincoln City"
    ],
    "Ludogorets": [
        "Ludogorets Razgrad"
    ],
    "MK Dons": [
        "Milton Keynes Dons"
    ],
    "Mainz": [
        "FSV Mainz 05"
    ],
    "Mansfield": [
        "Mansfield Town FC"
    ],
    "Marseille": [
        "Olympique de Marseille"
    ],
    "Mjallby": [
        "Mjällby AIF"
    ],
    "Monastir": [
        "US Monastir"
    ],
    "Neman Grodno": [
        "Neman"
    ],
    "Nice": [
        "OGC Nice"
    ],
    "Norwich": [
        "Norwich City"
    ],
    "Okayama": [
        "Fagiano Okayama"
    ],
    "Olimpia Asuncion": [
        "Olimpia"
    ],
    "Orgryte": [
        "Örgryte IS"
    ],
    "Paok Thessaloniki": [
        "PAOK"
    ],
    "Partizan Belgrade": [
        "FK Partizan"
    ],
    "Polissya Zhytomyr": [
        "Polessya"
    ],
    "Portland": [
        "Portland Timbers"
    ],
    "Potenza SC": [
        "Potenza Calcio"
    ],
    "Preusen Munster": [
        "Preussen Munster"
    ],
    "Rapid Bucharest": [
        "FC Rapid București"
    ],
    "Rebordosa": [
        "Rebordosa AC"
    ],
    "Rosenborg": [
        "Rosenborg BK"
    ],
    "Rotherham": [
        "Rotherham United"
    ],
    "SK Beveren": [
        "Waasland-Beveren"
    ],
    "Salgueiros": [
        "Sport Comércio e Salgueiros"
    ],
    "Salzburg": [
        "RB Salzburg"
    ],
    "Sbv Excelsior": [
        "Excelsior"
    ],
    "Sheff United": [
        "Sheffield United"
    ],
    "Shimizu": [
        "Shimizu S-Pulse"
    ],
    "Sociedad B": [
        "Real Sociedad B"
    ],
    "Steaua Bucharest": [
        "FCSB"
    ],
    "Strasbourg": [
        "RC Strasbourg"
    ],
    "Stuttgart": [
        "VfB Stuttgart"
    ],
    "Swansea": [
        "Swansea City"
    ],
    "Swieqi": [
        "Swieqi United"
    ],
    "Toluca": [
        "CD Toluca"
    ],
    "Troyes": [
        "Estac Troyes"
    ],
    "US Pergolettese": [
        "Pergolettese"
    ],
    "Universidad Catolica Del Ecuador": [
        "Universidad Católica"
    ],
    "V Dender EH": [
        "Dender"
    ],
    "Vannes OC": [
        "Vannes"
    ],
    "Viborg": [
        "Viborg FF"
    ],
    "Vicenza": [
        "Vicenza Virtus",
        "L.R. Vicenza"
    ],
    "Viseu": [
        "Académico Viseu",
        "Académico Viseu FC"
    ],
    "Vitoria Guimaraes": [
        "Vitória SC"
    ],
    "West Ham": [
        "West Ham United"
    ],
    "Westerlo": [
        "KVC Westerlo"
    ],
    "Wolverhampton": [
        "Wolves"
    ],
    "Young Boys": [
        "BSC Young Boys"
    ],
    "Yverdon": [
        "Yverdon Sport"
    ],
    "Zenit St Petersburg": [
        "Zenit Saint Petersburg"
    ]
}
# Brno, Aris Limassol, Charleroi e Majees foram confirmados a 30/11 (tests/test_team_aliases_pendentes_2026_11_30.py).
LEFT_OUT = ('Lobos Huerta FC',)
# Lista B confirmada a 29/11 (noite) com fontes públicas; Lobos Huerta FC -> Lobos ULMX rejeitado (clubes diferentes).
CONFIRMED_B = {"RC Kadiogo": ["RCK"], "Vanspor": ["Van BB"], "Smederevo": ["Semendrija 1924"], "APIA Leichhardt Tigers": ["Wests APIA"], "Masters Security": ["Masters Fc"], "Chicago": ["Chicago Fire"]}
REJECTED_PAIRS = (('Lobos Huerta FC', 'Lobos ULMX'),)
# Retirados a 29/11 (noite): a normalização passou a tratar ı e ł, por isso estes nomes já coincidem sem alias.
NOW_EQUAL = (('Bandirmaspor', 'Bandırmaspor'), ('LKS Lodz', 'ŁKS Łódź'), ('Widzew Lodz', 'Widzew Łódź'))
LEFT_OUT_PAIRS = (('Rapid Bucharest', 'Rapid'),)


def aliases():
    with patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(ALIASES_FILE.parent)}):
        return results_bsd.load_aliases()


class PendingAliases(unittest.TestCase):
    def test_reviewed_entries_present_and_doubtful_left_out(self):
        a = aliases()
        self.assertEqual(len(REVIEWED), 106)
        for bot, names in REVIEWED.items():
            with self.subTest(bot=bot):
                self.assertEqual(a[norm_team(bot)], names)
                for name in names:
                    self.assertNotEqual(norm_team(name), norm_team(bot))
        for bot in LEFT_OUT:
            self.assertNotIn(norm_team(bot), a)
        for bot, names in CONFIRMED_B.items():
            self.assertEqual(a[norm_team(bot)], names)
        for bot, name in REJECTED_PAIRS:
            self.assertNotIn(name, a.get(norm_team(bot), []))
        for bot, name in NOW_EQUAL:
            self.assertEqual(norm_team(bot), norm_team(name))
            self.assertNotIn(norm_team(bot), a)
        for bot, name in LEFT_OUT_PAIRS:
            self.assertNotIn(name, a.get(norm_team(bot), []))


if __name__ == '__main__':
    unittest.main()
