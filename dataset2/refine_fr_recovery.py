"""Build a new review batch from the French revision 4 Markdown."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import segmentation as seg
from rebuild_fr_recovery import appointments, expand_titles
from fr_recovery_boundaries import prepare
from fr_recovery_tables import transcribe
from fr_recovery_notices import classify, repair_pages


def build(src,dest):
    dest.mkdir(exist_ok=False)
    headings = []
    with (dest/'segments.jsonl').open('x') as out, (dest/'manifest.jsonl').open('x') as manifest:
        for m in map(json.loads,(src/'manifest.jsonl').read_text().splitlines()):
            key=m['issue']
            pdf=Path(m['source'])
            if hashlib.sha256(pdf.read_bytes()).hexdigest()!=m['sha256']:
                raise ValueError(key)
            rel=Path('journal-officiel/fr')/(key+'.md')
            path=dest/rel
            path.parent.mkdir(parents=True,exist_ok=True)
            text=(src/rel).read_text()
            if key=='1976/046':
                text=transcribe(text,dest)
            text=repair_pages(key,text,pdf)
            path.write_text(text)
            chunks=re.split(r'<!-- page:\d+ -->',text)[1:]
            if len(chunks)!=len(m['pages']):
                raise ValueError(key)
            m['pages']=[[i,method,len(chunks[i-1].strip())] for i,method,_ in m['pages']]
            print(json.dumps(m),file=manifest)
            flags, records=([],appointments(path)) if key=='1995/078' else prepare(path,key)
            rows=list(seg.segment(path,dest,6000,(flags,classify(records,rel,headings))))
            expand_titles(rows)
            for row in rows:
                print(json.dumps(row,ensure_ascii=False),file=out)
    with (dest/'section_headings.jsonl').open('x') as out:
        for row in headings:
            print(json.dumps(row,ensure_ascii=False),file=out)
    subprocess.run([sys.executable,str(Path(__file__).with_name('make_fr_clean.py')),
                    str(dest/'segments.jsonl'),str(dest/'clean.jsonl'),'--keep-distinct-articles'],check=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    build(args.source,args.destination)
