"""Classify previously untitled French blocks without guessing an act title."""
import re

import segmentation as seg

OPEN = re.compile(r'^Par (?:décret n[°o]+\s*\d+-\d+|arrêté )')
DATE = re.compile(r'^Par (?:décret|arrêté) .+?\b(?:19|20)\d{2}\s*[.:](?=\s|$)')
HEADING = re.compile(r'^(?:Avis aux propriétaires|Comptes de la Caisse|Tableau parcellaire rectificatif|'
                     r'Rectificatif au JORT|Liste des agents|Modification au tableau complémentaire|'
                     r'LISTE D.APTITUDE|LOTERIE NATIONALE|Situation générale décadaire)')


def split_notices(lines):
    cuts = [i for i,l in enumerate(lines) if OPEN.match(l.text)]
    if not cuts:
        return []
    blocks = []
    for i,j in zip(cuts,cuts[1:]+[len(lines)]):
        text = ' '.join(l.text for l in lines[i:min(j,i+4)])
        match = DATE.match(text)
        if not match:
            return []
        title = match[0].rstrip('.: ')
        number = re.match(r'Par décret n[°o]+\s*(\d+-\d+)', title)
        metadata = dict(title=title, issuer=None,
                        instrument_type='decret' if number else 'arrete',
                        instrument_number=number[1] if number else None)
        # Keep section headings on the first block, as in the source.
        block = lines[0 if i==cuts[0] else i:j]
        blocks.append((block, 'act', metadata, [], block[0].number))
    return blocks


def classify(records, source, headings):
    for record in records:
        lines, kind, meta, flags, parent = record
        if kind == 'article' and meta.get('instrument_number') == '76-577':
            flags = [f for f in flags if f != 'ocr_table_review']
            yield lines,kind,meta,flags,parent
            continue
        if kind=='act' and meta.get('instrument_number')=='76-586':
            parts = split_notices(lines)
            if len(parts)!=2:
                raise ValueError('Check printed page 1646')
            yield from parts
            continue
        if kind != 'act' or meta.get('title') or 'missing_act_title' not in flags:
            yield record
            continue
        notices = split_notices(lines)
        if notices:
            yield from notices
            continue
        text = ' '.join(l.text for l in lines)
        body = text.removeprefix('décrets et arrêtés ')
        if (body.isupper() and body.startswith(('MINIST', 'PREMIER MINISTERE', 'PRESIDENCE', 'CHAMBRE DES DEPUTES'))
                and len(body)<200 and not re.search(r'\d', body)):
            pages, spans = seg.provenance(lines)
            headings.append(dict(source_path=str(source), page_range=pages,
                                 source_line_ranges=spans, text=text))
            continue
        # A single OCR block sometimes contains several unrelated notices.
        starts = []
        for i,l in enumerate(lines):
            if l.text.startswith(('Situation générale décadaire','Liste des agents temporaires', 'TRIBUNAL IMMOBILIER DE TUNISIE',
                                  'SITUATION GENERALE DECADA', 'AVIS DE BORNAGE')):
                starts.append(i)
            elif re.match(r'^\.? ?Suivant ré\w+ N° 628\d\d',l.text):
                starts.append(i)
        if starts:
            if lines[starts[0]].text.startswith('SITUATION'):
                tribunal = next(i for i in starts if lines[i].text.startswith('TRIBUNAL'))
                starts.remove(tribunal)
            for i,j in zip(starts,starts[1:]+[len(lines)]):
                title = lines[i].text
                if title.startswith('Liste des agents temporaires'):
                    last = next(t for t in range(i,j) if "au titre de l'année" in lines[t].text)
                    title = ' '.join(l.text for l in lines[i:last+1])
                elif 'Suivant' in title:
                    title = 'Réquisition N° ' + re.search(r'628\d\d',title)[0]
                begin = 0 if i==starts[0] else i
                if lines[starts[0]].text.startswith('SITUATION'):
                    if i==starts[0]:
                        j=tribunal
                    elif i==starts[1]:
                        begin=tribunal
                block=lines[begin:j]
                yield block,kind,dict(meta,title=title),['ocr_source_review'],block[0].number
            continue
        if 'ACCORD INTERIMAIRE' in text:
            i = next(i for i,l in enumerate(lines) if l.text=='ACCORD INTERIMAIRE')
            title = ' '.join(l.text for l in lines[i:i+3])
            yield lines,kind,dict(meta,title=title),['ocr_table_review'],parent
            continue
        if text.startswith('MINIST') and len(text)<105 and source.parts[2] in ('1986','1987'):
            pages, spans = seg.provenance(lines)
            headings.append(dict(source_path=str(source),page_range=pages,source_line_ranges=spans,
                                 text=text,review='noisy_section_heading'))
            continue
        titles = [l.text for l in lines if HEADING.match(l.text)]
        if len(titles)==1:
            title = titles[0]
            if title.startswith('Liste des agents à intégrer'):
                title = ' '.join(text[text.index(title):].split('Messieurs')[0].split())
            elif title.startswith('Liste des agents'):
                i = next(i for i,l in enumerate(lines) if l.text==title)
                title = ' '.join(l.text for l in lines[i:i+3])
            if title.startswith('Avis aux propriétaires'):
                flags = [*flags,'french_text_unavailable']
            if title.startswith('Comptes de la Caisse'):
                flags = [*flags,'ocr_table_review']
            yield lines,kind,dict(meta,title=title),[f for f in flags if f!='missing_act_title'],parent
        else:
            yield record


def repair_pages(key, text, pdf):
    from collections import Counter
    from rebuild_fr_recovery import extract_page

    layouts = {'1995/070': (5, 347, 765), '1995/073': (8, 0, 735),
               '1995/075': (7, 0, 765)}
    extra = {'2006/066': [34,37,39,51,52], '1995/072': [6], '1995/075': [6]}
    for page in extra.get(key, []):
        marker = f'<!-- page:{page} -->'
        before, rest = text.split(marker)
        old, next_page, after = rest.partition(f'<!-- page:{page+1} -->')
        new = extract_page(pdf,page,[(0,765,True),(765,842,False)])
        if Counter(''.join(old.split())) != Counter(''.join(new.split())):
            raise ValueError((key,page))
        text = before + marker + '\n' + new + '\n\n' + next_page + after
    if key in layouts:
        page, top, bottom = layouts[key]
        bands = ([(0, top, False)] if top else []) + [(top, bottom, True), (bottom, 842, False)]
        new = extract_page(pdf, page, bands)
        marker = f'<!-- page:{page} -->'
        before, rest = text.split(marker)
        old, next_page, after = rest.partition(f'<!-- page:{page+1} -->')
        if Counter(''.join(old.split())) != Counter(''.join(new.split())):
            raise ValueError(f'Character change on {key} page {page}')
        return before + marker + '\n' + new + '\n\n' + next_page + after
    if key == '2005/015':
        a = text.index('MINISTERE DES AFFAIRES SOCIALES,', text.index('<!-- page:11 -->'))
        b = text.index('N°15 Journal Officiel', a)
        names = [line.split(',')[0]+',' for line in text[a:b].splitlines() if line.startswith('- ')]
        if len(names) != 10:
            raise ValueError(names)
        return text[:a] + '\n'.join(names) + """

MINISTERE DES AFFAIRES SOCIALES, DE LA SOLIDARITE ET DES TUNISIENS A L'ETRANGER
Décret n° 2005-321 du 16 février 2005, portant organisation administrative et financière et les modalités de fonctionnement de la caisse nationale d'assurance maladie.
Le Président de la République,
Sur proposition du ministre des affaires sociales, de la solidarité et des Tunisiens à l’étranger,

""" + text[b:]
    if key == '1987/041':
        a = text.index('ARIANE FINE RLU')
        b = text.index('INTEGRATION', a)
        c = text.index('MINISTERE DES COMMUNICATIONS', b)
        end = text.index('Gacem Tellili', c)
        return text[:a] + 'MINISTERE DES COMMUNICATIONS\n' + text[b:c] + text[end:]
    if key == '1976/046':
        return text.replace('ACCORD INTERIMATRE','ACCORD INTERIMAIRE').replace(
            'Par décret n°°76-586','Par décret n° 76-586').replace(
            'Par décret no 76-587','Par décret n° 76-587')
    return text
