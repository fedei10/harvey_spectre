import csv

import segmentation as seg
from fr_recovery_boundaries import continuations
from fr_recovery_notices import split_notices
from fr_recovery_tables import SCALES, dinars, transcribe


def make_lines(*strings):
    return [seg.Line(1, i, s, seg.matching_text(s), False) for i,s in enumerate(strings,1)]


def test_reference_in_wrapped_heading():
    lines = make_lines('Décret n° 95-1689 du 13 septembre 1995, modifiant le',
                       'décret n° 93-670 du 29 mars 1993 relatif aux',
                       'programmes scolaires.',
                       'Article premier. - Texte.',
                       'Décret n° 95-1690 du 13 septembre 1995, modifiant le',
                       'décret n° 92-1183 du 22 juin 1992 relatif aux',
                       'horaires.')
    records = list(seg.journal(list(continuations(lines))))
    assert [r[2]['instrument_number'] for r in records] == ['95-1689','95-1689','95-1690']


def test_notices_remain_separate_and_keep_all_lines():
    lines = make_lines('NOMINATIONS','Par décret n° 2009-89 du 15 janvier 2009.',
                       'Texte A.', 'Par décret n° 2009-90 du 15 janvier 2009.', 'Texte B.')
    records = split_notices(lines)
    assert [r[2]['instrument_number'] for r in records] == ['2009-89','2009-90']
    assert [line for r in records for line in r[0]] == lines
    assert split_notices(make_lines('Par décret n° 2009-90 sans date')) == []


def test_salary_table_transcription(tmp_path):
    text = """<!-- page:51 -->
Traitement Annuel (Dinars)
Art. 2. — La rémunération afférente aux divers échelons
EMPLOIS | Echelons
Art. 3. — Les Ministres des Finances"""
    result = transcribe(text,tmp_path)
    data = list(csv.DictReader((tmp_path/'salary_76_577.csv').open()))
    assert len(SCALES)==11 and len(data)==117
    rates = {(r['emploi'],int(r['rang'])):int(r['millimes_annuels']) for r in data}
    assert len(rates)==117
    assert rates['Chef chorale',10] == 1663950
    assert rates['Chef d’orchestre',10] == 1633950
    assert rates['Chef d’orchestre',5] == 1288950
    assert rates['Régisseur',5] == 1228950
    assert all(f'| {step} | {dinars(rate)} |' in result for (_,step),rate in rates.items())
