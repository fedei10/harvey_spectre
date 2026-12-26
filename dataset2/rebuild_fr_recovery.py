"""Offline corrections for the reviewed 17-issue French recovery, in a fresh directory."""
import argparse
from collections import Counter
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import segmentation as seg
from fr_recovery_boundaries import prepare, restore_columns, read_scan_columns


# Rectangles in PDF points (72 dpi), measured on these specific JORT pages.
def extract_page(pdf, page, bands):
    parts = []
    for top, bottom, columns in bands:
        for left, right in ([(0, 298), (298, 595)] if columns else [(0, 595)]):
            data = subprocess.check_output([
                'pdftotext', '-r', '72', '-f', str(page), '-l', str(page),
                '-x', str(left), '-y', str(top), '-W', str(right-left),
                '-H', str(bottom-top), str(pdf), '-'])
            parts.append(data.decode().strip())
    return '\n\n'.join(parts)


def repair(key, text, pdf):
    if key == '1976/046':
        # Visually checked on scan page 2, printed page 1640.
        old = 'Loi n° 6-60 du 12 juillet 1976'
        if text.count(old) != 1:
            raise ValueError('Unexpected OCR source')
        return (text.replace(old, old.replace('6-60', '76-60'))
                .replace('Habib Beurgutba', 'Habib Bourguiba', 1)
                .replace('Ârticle Unique.', 'Article Unique.', 1))
    if key == '2005/015':
        text = text.replace('Atticle premier. - Sont rattachées', 'Article premier. - Sont rattachées')
    if key == '1986/047':
        # Printed p.916 has two pairs of columns separated by a ministry banner.
        start = text.index('MINISTERE DE LA FONCTION PUBLIQUE ET DE LA REFORME ADMINISTRATIVE', text.index('<!-- page:4 -->'))
        middle = text.index('Art. 3. — Le Premier ministre, le ministre du plan', start)
        end = text.index('5 janvier 1982 sont abrogées', middle)
        return text[:start] + text[middle:end] + text[start:middle] + text[end:]
    layouts = {
        '1995/072': {5: [(0,770,True),(770,842,False)]},
        '1995/078': {3: [(0,110,False),(110,770,True),(770,842,False)],
                     4: [(0,550,True),(550,842,False)]},
    }
    # Text-layer pages with interleaved columns. Exclude spanning headers
    # and footers from the split and check every non-whitespace character.
    pages = {'1995/070': [13,14,15], '1995/063': [4,9,10,12],
             '1995/071': [3,4,5], '1995/072': [4], '1995/073': [4,5], '1995/075': [5],
             '2006/066': [29,30,31,32,33], '2009/007': [8,9,10,11], '2022/036': [10]}
    for p in pages.get(key, []):
        y = 756 if key in ('2009/007', '2022/036') else 768
        if (key,p) == ('1995/070',15):
            y = 350
        top = 105 if (key,p) in {('2006/066',29),('1995/071',3)} else 0
        bands = ([(0,top,False)] if top else []) + [(top,y,True),(y,842,False)]
        body = extract_page(pdf,p,bands)
        marker = f'<!-- page:{p} -->'
        before, rest = text.split(marker)
        next_marker = f'<!-- page:{p+1} -->'
        old, _, after = rest.partition(next_marker)
        if not after:
            next_marker = ''
        if Counter(''.join(old.split())) != Counter(''.join(body.split())):
            raise ValueError((key,p,'column extraction changed characters'))
        text = before + marker + '\n' + body + '\n\n' + next_marker + after
    for p, bands in layouts.get(key, {}).items():
        body = extract_page(pdf, p, bands)
        # Footer issue numbers otherwise enter the preceding article.
        body = re.sub(r'(?m)^N° (?:72|78)$', '', body)
        if key == '1995/072':
            # Lowercase citations wrapped in the middle of a preamble.
            body = body.replace('complété par le\ndécret n°', 'complété par le décret n°')
            body = body.replace("MINISTERE DES DOMAINES DE L'ETAT\nET DES", "MINISTERE DES DOMAINES DE L'ETAT ET DES")
        body = re.sub(r'(?m)^(Par décret n° )', r'\n\1', body)
        before, rest = text.split(f'<!-- page:{p} -->')
        marker = f'<!-- page:{p+1} -->'
        text = before + f'<!-- page:{p} -->\n' + body + '\n\n' + marker + rest.split(marker)[1]
    return text


def appointments(path):
    # The standard contents detector skips the entire appointments section.
    lines = seg.read_lines(path)
    start = next(i for i,l in enumerate(lines) if l.page == 3 and '95-1739' in l.text)
    end = next(i for i,l in enumerate(lines) if l.page == 4 and l.key == 'avis et communications')
    cuts = [i for i in range(start, end) if re.match(r'^Par (décret n°|arrêtés? )', lines[i].text)]
    for i,j in zip(cuts, cuts[1:] + [end]):
        block = lines[i:j]
        while block and block[-1].text.isupper():
            block.pop()
        # Keep the body intact even when its last line starts with 'ministère'.
        heading = block[0].text
        if not heading.endswith('.'):
            heading += ' ' + block[1].text
        if not re.search(r'1995\.$', heading):
            raise ValueError(heading)
        number = re.search(r'95-\d+', heading)
        metadata = dict(title=heading.rstrip('.'), issuer=None,
                        instrument_type='decret' if number else 'arrete',
                        instrument_number=number[0] if number else None)
        yield block, 'act', metadata, [], block[0].number
    yield from seg.journal(lines[end:])


def expand_titles(rows):
    titles = {}
    for row in rows:
        title = row.get('title') or ''
        if row['kind'] != 'act_context' or not re.match(r'^(Décret|Loi|Arrêté)\b', title):
            continue
        title_start = title.removesuffix('-')
        _, found, tail = row['text'].partition(title_start)
        if not found:
            continue
        heading = re.split(
            r'\s+(?:Le Président de la République,|Au nom du [Pp]euple,|Le ministre [^,]{1,110},|Le Premier ministre,)',
            title_start + tail, maxsplit=1)
        if len(heading) != 2:
            continue
        heading = heading[0].replace('à\n\ntitre privé', 'à titre privé')
        if len(title) < len(heading) <= 500 and heading.endswith('.') and '\n\n' not in heading:
            titles[row['parent_id'], title] = heading
    for row in rows:
        key = row['parent_id'], row.get('title')
        if key in titles:
            row['title'] = titles[key]


def build(src, dest):
    dest.mkdir(exist_ok=False)
    manifest = []
    with (dest/'segments.jsonl').open('x') as out:
        for m in map(json.loads,(src/'manifest.jsonl').read_text().splitlines()):
            key = m['issue']
            pdf = Path(m['source'])
            if hashlib.sha256(pdf.read_bytes()).hexdigest() != m['sha256']:
                raise ValueError(key)
            rel = Path('journal-officiel/fr') / (key+'.md')
            path = dest/rel
            path.parent.mkdir(parents=True,exist_ok=True)
            text = repair(key,(src/rel).read_text(),pdf)
            if key == "1976/046":
                text = read_scan_columns(pdf, restore_columns(text))
            path.write_text(text)
            chunks = re.split(r'<!-- page:\d+ -->', text)[1:]
            if len(chunks) != len(m['pages']):
                raise ValueError('Page loss')
            manifest.append(dict(m, pages=[[i, method, len(chunks[i-1].strip())]
                                          for i, method, _ in m['pages']]))
            prepared = ([],appointments(path)) if key=='1995/078' else prepare(path, key)
            rows = list(seg.segment(path,dest,6000,prepared))
            expand_titles(rows)
            for row in rows:
                print(json.dumps(row,ensure_ascii=False),file=out)
    with (dest/'manifest.jsonl').open('x') as f:
        for m in manifest:
            print(json.dumps(m), file=f)
    subprocess.run([sys.executable,str(Path(__file__).with_name('make_fr_clean.py')),
                    str(dest/'segments.jsonl'),str(dest/'clean.jsonl'),'--keep-distinct-articles'],check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    args = parser.parse_args()
    build(args.source,args.destination)
