"""S4/F2: the final claims barrier cannot be bypassed with Unicode disguises."""
import unittest

from scangoal import notify

DISGUISES = (
    'tática va​lidada',             # zero-width space
    'tática va⁠lidada',             # word joiner
    'tática cert­ificada',          # soft hyphen
    'tática ‮validada',             # bidi override
    'tática vаlidada',                   # Cyrillic а
    'tática соnfirmada',                 # Cyrillic с, о
    'tática ᴠalidada',                   # Latin small capital V
    'tática ＶＡＬＩＤＡＤＡ',             # full width
    'tática 𝐟𝐨𝐫𝐭𝐞',                      # mathematical bold
    'tática ⅽertificada',                # Roman numeral c
    'tática vaլidada',                   # Armenian lookalike not in the table: mixed-script word
)

HARMLESS = (
    'Łódź — Beşiktaş · Over 2.5 @1.85',
    'Ολυμπιακός — Spartak Москва · Under 2.5',
    'Estado científico: nenhuma tática certificada — sem registo.',
    'Dinamo Zagreb — Hajduk Split',
)


class GuardClaimsUnicode(unittest.TestCase):
    def test_disguised_claims_are_detected_and_blocked(self):
        for text in DISGUISES:
            with self.subTest(text=text):
                self.assertTrue(notify.positive_claims(text, {}))
                self.assertFalse(notify.guard_claims(text, {}))

    def test_real_team_names_in_other_alphabets_still_pass(self):
        for text in HARMLESS:
            with self.subTest(text=text):
                self.assertEqual(notify.positive_claims(text, {}), [])
                self.assertTrue(notify.guard_claims(text, {}))


if __name__ == '__main__':
    unittest.main()
