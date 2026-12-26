"""French recovery only. Keep original line numbers for structural decisions."""
import re
from dataclasses import replace

import segmentation as seg

# First body pages checked against the contents and opening acts.
BODY = {'1995/072': (3, 'décrets et arrêtés'), '2009/007': (4, 'lois'),
        '2022/036': (3, 'Décrets et arrêtés')}


def continuations(lines):
    for i, line in enumerate(lines):
        if (i and (not line.blank_before or lines[i-1].text.endswith("article premier du"))
                and lines[i-1].page == line.page
                and re.search(r'\b(?:le|la|du|par|par le de)$', lines[i-1].text)
                and re.match(r'^(?:décret|loi|arrêté) ', line.text)):
            line = replace(line, key='suite ' + line.key)
        if i and not line.blank_before and lines[i-1].page == line.page:
            previous = lines[i-1].text
            if ((previous.endswith('de l’ex-') and line.text.startswith('ministère '))
                    or (previous.endswith('par le') and line.text.startswith('décret n°'))
                    or (re.search(r'\b(?:au|du|le|un)$', previous)
                 and re.match(r'^[Mm]inistère ', line.text))
                    or (re.search(r'\b(?:portant|la|de|leur)$', previous)
                        and line.text.startswith('nomination '))):
                # Only change the classifier input. Render the original text.
                line = replace(line, key='suite ' + line.key)
        yield line


def prepare(path, key):
    lines = seg.read_lines(path)
    # Standalone issue numbers beside the gazette masthead are running footers.
    raw = path.read_text().splitlines()
    footer = re.compile(r"N°\s*0*" + str(int(key.split('/')[1])))
    lines = [l for l in lines if not (footer.fullmatch(l.text) and any(
        'Journal Officiel de la République Tunisienne' in t
        for t in raw[max(l.number-6,0):l.number+5]))]
    if key in BODY:
        page, heading = BODY[key]
        start = next(i for i, line in enumerate(lines)
                     if line.page == page and line.text == heading)
        lines, flags = lines[start:], []
    else:
        lines, flags = seg.body_lines(lines, 'journal-officiel')
    if key == '1986/047':
        lines = [replace(l, key=l.key.removeprefix('fait a '))
                 if l.page in (4,5) and l.text.startswith('Fait à Tunis,') else l for l in lines]
    if key == '1976/046':
        # OCR in salary tables contains unmatched quotation marks. These
        # are not quoted replacement articles. Keep the actual rendering.
        lines = [replace(l, key=l.key.removeprefix('fait a '))
                 if l.page in (51, 53) and l.text.startswith('Fait à Tunis,')
                 else l for l in lines]
        return flags, scanned_decrees(list(continuations(lines)))
    return flags, seg.journal(list(continuations(lines)))


def scanned_decrees(lines):
    start = next(i for i,l in enumerate(lines) if l.page == 51 and l.text == 'REMUNERATION')
    end = next(i for i,l in enumerate(lines) if l.page == 53 and l.text.startswith('MINISTERE DE LA SANTE'))
    yield from seg.journal(lines[:start])
    decree = lines[start:end]
    title = decree[1]
    if not title.text.startswith('Décret n° 76-577 '):
        raise ValueError('Unexpected heading on printed page 1689')
    meta = dict(title=title.text, instrument_type='decret', instrument_number='76-577',
                issuer=None)
    cuts = [next(i for i,l in enumerate(decree) if l.text.startswith(prefix))
            for prefix in ('Article Premier.', 'Art. 2.', 'Art. 3.', 'Fait à Tunis,')]
    yield decree[:cuts[0]], 'act_context', meta, [], title.number
    for label,i,j in zip(('premier','2','3'), cuts, cuts[1:]):
        flags = ['ocr_table_review'] if label != '3' else []
        yield decree[i:j], 'article', dict(meta, article_label=label), flags, title.number
    yield decree[cuts[-1]:], 'act_signature', meta, [], title.number
    split = next(i for i,l in enumerate(lines[end:], end) if l.page == 54)
    yield from seg.journal(lines[end:split])
    yield from seg.journal(lines[split:])


def restore_columns(text):
    """Reviewed scan 1976/046, printed pages 1683, 1689 and 1691."""
    start = text.index('Décret n° 76-576 du 28 juin 1976, portant fixation')
    end = text.index('Vu le décret', start)
    # The preceding scan contains two article number substitutions on p.49.
    body = text[end:text.index('<!-- page:51 -->')]
    body = body.replace('Art. 58. — Le maître de ballet adjoint est recruté',
                        'Art. 59. — Le maître de ballet adjoint est recruté')
    body = body.replace('Art. 68. — Le chef de chorale dirige',
                        'Art. 65. — Le chef de chorale dirige')
    body = re.sub(r'(?m)^Art[,.]? (\d+)[,.]? —', r'Art. \1. —', body)
    body = body.replace('Article Premier, —', 'Article Premier. —')
    text = text[:end] + body + text[text.index('<!-- page:51 -->'):]
    text = text[:start] + """Décret n° 76-576 du 28 juin 1976, portant fixation du statut particulier des agents contractuels de l'Ensemble National des Arts Populaires relevant du Ministère des Affaires Culturelles.
Nous, Habib Bourguiba, Président de la République Tunisienne.
Vu la loi No 66-27 du 30 avril 1966, portant promulgation du code du travail;
Vu la loi No 68-12 du 3 juin 1968, portant statut général des personnels de l'Etat, des collectivités publiques locales et des établissements publics à caractère administratif;
""" + text[end:]
    start = text.index('<!-- page:51 -->')
    end = text.index('Traitement Annuel (Dinars)', start)
    text = text[:start] + """<!-- page:51 -->
rangés sans ancienneté à compter du 1er janvier 1975 à un échelon comportant une rémunération égale ou, à défaut, immédiatement supérieure à celle qu'ils percevaient dans leur ancienne situation.

Chapitre V. — Dispositions finales
Art. 83. — Les Ministres des Finances et des Affaires Culturelles, sont chargés, chacun en ce qui le concerne, de l'exécution du présent décret qui sera publié au Journal Officiel de la République Tunisienne.
Fait à Tunis, le 28 juin 1976
P. le Président de la République Tunisienne
et par délégation
Le Premier Ministre
HEDI NOUIRA

REMUNERATION
Décret n° 76-577 du 28 juin 1976, relatif au classement hiérarchique et à la rémunération des agents contractuels de l'Ensemble National des Arts Populaires relevant du Ministère des Affaires Culturelles.
Nous, Habib Bourguiba, Président de la République Tunisienne,
Vu la loi No 68-12 du 3 juin 1968, portant statut général des personnels de l'Etat, des collectivités publiques locales et des établissements publics à caractère administratif;
Vu le décret No 76-576 du 28 juin 1976, portant statut particulier de l'ensemble national des arts populaires relevant du Ministère des Affaires Culturelles;
Vu l'avis du Ministre des Finances;
Sur la proposition du Ministre des Affaires Culturelles,
Décrétons :
Article Premier. — Le classement hiérarchique et la rémunération des agents contractuels de l'Ensemble National des Arts Populaires sont fixés comme suit :

""" + text[end:]
    text = text.replace('Art, 2. — La rémunération afférente', 'Art. 2. — La rémunération afférente')
    start = text.index('Art. 3. — Les Ministres des Finances', text.index('<!-- page:53 -->'))
    end = text.index('<!-- page:54 -->', start)
    return text[:start] + """Art. 3. — Les Ministres des Finances et des Affaires Culturelles sont chargés, chacun en ce qui le concerne, de l'exécution du présent décret qui prend effet à compter du 1er janvier 1975 et qui sera publié au Journal Officiel de la République Tunisienne.
Fait à Tunis, le 28 juin 1976
P. le Président de la République Tunisienne
et par délégation
Le Premier Ministre
HEDI NOUIRA

MINISTERE DE LA SANTE PUBLIQUE
NOMINATION

Par décret n° 76-589 du 9 juillet 1976 :
Monsieur Brahim Gherib, pharmacien biologiste chef de service est nommé inspecteur divisionnaire de la Santé Publique.

""" + text[end:]


def read_scan_columns(pdf, text):
    """Re-OCR two interleaved scans, preserving the originals in the source batch."""
    import os
    import subprocess

    start = text.index("Arrêté du Ministre de l'Intérieur du ? juillet 1976, relatif", text.index('<!-- page:33 -->'))
    end = text.index("Le Ministre de l'Intérieur,", start)
    text = text[:start] + """Arrêté du Ministre de l'Intérieur du 2 juillet 1976, relatif à l'examen professionnel pour la nomination en qualité de fonctionnaires titulaires des agents temporaires de la catégorie « C » du Ministère de l'Intérieur et des Communes et occupant des emplois de dactylographe.

""" + text[end:]
    for page in (34, 35):
        columns = []
        for x in (0, 1050):
            image = subprocess.check_output([
                'pdftoppm', '-f', str(page), '-singlefile', '-scale-to', '3000',
                '-gray', '-x', str(x), '-W', '1050', '-y', '242', '-H', '2698',
                str(pdf)], stderr=subprocess.PIPE)
            columns.append(subprocess.check_output(
                ['tesseract', 'stdin', 'stdout', '-l', 'fra'], input=image,
                env=dict(os.environ, OMP_THREAD_LIMIT='1')).decode().strip())
        if page == 34:
            columns[0] = columns[0].replace('notamment son\narticle 13-', 'notamment son article 13;')
            start = columns[1].index('Arrête :')
            end = columns[1].index('Tunis, le 2 juillet 1976', start)
            columns[1] = columns[1][:start] + """Arrête :
Article Premier. — Un examen professionnel pour la nomination en qualité de hajebs titulaires de 49 agents temporaires de la catégorie « D » du Ministère de l'Intérieur et des Communes occupant des emplois de hajeb aura lieu le 8 octobre 1976.
Art. 2. — La clôture de la liste des candidatures est fixée au 22 septembre 1976.
""" + columns[1][end:]
            columns[0] = columns[0].replace('du ? juillet 1976, relatif','du 2 juillet 1976, relatif')
        before = text[:text.index(f'<!-- page:{page} -->')]
        after = text[text.index(f'<!-- page:{page+1} -->'):]
        text = before + f'<!-- page:{page} -->\n' + '\n\n'.join(columns) + '\n\n' + after
    return text
