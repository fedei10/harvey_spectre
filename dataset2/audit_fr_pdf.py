"""Compare original strict matches and independently extracted source lines."""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import hashlib
import json
import re
import subprocess
import sys


def norm(s):
    return re.sub(r'\s+', '', s.casefold())


def canon(s):
    # The segmenter rejoins words hyphenated at the end of a printed line.
    return norm(re.sub(r'(?<=[a-zA-ZÀ-ÿ])-[ \t]*\n+\s*(?=[a-zà-ÿ])','',s))


def pdf_pages(pdf, *options):
    output = subprocess.check_output(['pdftotext',*options,str(pdf),'-'],stderr=subprocess.PIPE)
    return output.decode().split('\f')


def physical_views(pdf, pages):
    # Independent Poppler word coordinates in points. Exclude only the
    # bottom margin where these 595x842 text-layer issues print folios.
    import xml.etree.ElementTree as ET
    data = subprocess.check_output(['pdftotext','-bbox',str(pdf),'-'],stderr=subprocess.PIPE)
    doc = ET.fromstring(data.translate(None, bytes(i for i in range(32) if i not in (9,10,13))))
    views = [[], [], []]
    for page in doc.findall('.//{*}page'):
        width = float(page.attrib['width'])
        words = [(float(w.attrib['xMin']),float(w.attrib['yMin']),w.text or '')
                 for w in page.findall('.//{*}word')]
        for i,method in enumerate(('default','rows','columns')):
            body = [w for w in words if w[1]<755]
            if method!='default':
                body.sort(key=lambda w:(method=='columns' and w[0]>=width/2,round(w[1]/3),w[0]))
            views[i].append(norm(''.join(w[2] for w in body)))
    return [v for v in views if len(v)==len(pages)-1]


def audit(root, output=None):
    rows = list(map(json.loads,(root/'clean.jsonl').read_text().splitlines()))
    by_issue = defaultdict(list)
    for row in rows:
        by_issue[row['source_path']].append(row)
    results = []
    for m in map(json.loads,(root/'manifest.jsonl').read_text().splitlines()):
        pdf = Path(m['source'])
        if hashlib.sha256(pdf.read_bytes()).hexdigest()!=m['sha256']:
            raise ValueError(pdf)
        source = 'journal-officiel/fr/'+m['issue']+'.md'
        lines = (root/source).read_text().splitlines()
        pages = pdf_pages(pdf)
        strict = [norm(s) for s in pages]
        views = [[canon(s) for s in data] for data in
                 [pages,pdf_pages(pdf,'-raw'),pdf_pages(pdf,'-layout')]]
        geometry = physical_views(pdf,pages)
        scanned = {i for i,method,_ in m['pages'] if method=='ocr'}
        for r in by_issue[source]:
            lo,hi = r['page_range']
            text = norm(r['text'])
            if scanned.intersection(range(lo,hi+1)):
                status = 'scan'
            elif text in ''.join(strict[lo-1:hi]):
                status = 'exact'
            elif any(text in ''.join(view[lo-1:hi]) for view in views):
                status = 'alternate_order_or_hyphenation'
            else:
                spans = [(span['page'],lines[n-1]) for span in r['source_line_ranges']
                         for n in range(span['start_line'],span['end_line']+1)]
                if not spans or not all(norm(line) in strict[p-1] for p,line in spans):
                    status = 'check_source_lines'
                elif text in canon('\n'.join(s for p,s in spans)):
                    if any(text in ''.join(view[lo-1:hi]) for view in geometry):
                        status = 'coordinate_match'
                    else:
                        status = 'lines_only_check_order'
                else:
                    status = 'check_rendering'
            results.append((r['id'],r['parent_id'],status))
    assert len(results)==len(rows)
    with (output or root/'pdf_checks.csv').open('w') as f:
        writer=csv.writer(f)
        writer.writerow(['id','parent_id','result'])
        writer.writerows(results)
    print(Counter(s for _,_,s in results))
    for group in [('exact','scan'),('exact','scan','alternate_order_or_hyphenation','coordinate_match')]:
        bad={p for _,p,s in results if s not in group}
        print(group, sum(p in bad for _,p,_ in results))


if __name__=='__main__':
    audit(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv)>2 else None)
