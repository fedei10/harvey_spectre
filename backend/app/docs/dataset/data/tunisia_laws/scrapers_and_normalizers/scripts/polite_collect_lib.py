#!/usr/bin/env python3
"""Shared polite-collector runtime for IS B-deild and AU-SA (written 2026-10-17, same conventions as ee_t2_collect.py).
 - official host only (host lock), TLS verify ON (default urllib context, never disabled), no Wayback/CDX
 - robots.txt fetched at start and honoured (Allow/Disallow with * and $, longest match; Crawl-delay raises the delay); robots fetch 403/5xx => REFUSE (never assume allow); 404 => no rules
 - delay floor per collector, StrictGuard memory guard (pause<3584/resume>=4200x30s/TERM<1500x10s/instant<1000/RSS 300MB), 3-strike 403/429/503 => HOLD file + stop
 - transient errors retried 3x with 5/10/20s backoff; atomic 200-record chunks + fsynced append-only ledger; resume skips ledger ids; NOCHUNK3 is enforced by the guarded launcher
 - never deletes anything; no network at import time"""
import os, sys, re, io, json, time, gzip, subprocess, resource, urllib.request, urllib.error, urllib.parse
sys.path.insert(0, '/workspace/scripts')
import strict_mem_guard as SG

GUARD_OVR = dict(hard_term_memavail=1500, hard_term_sustain_s=10.0, instant_term_memavail=1000, pause_memavail=3584, resume_memavail=4200, resume_hold_s=30, rss_limit_mb=300, max_pause_s=900)
class Strike(Exception): pass
class Refuse(Exception): pass
def now(): return time.strftime('%Y-%m-%dT%H:%M:%S%z')
def atomic_write(path, data):
    t = str(path) + '.tmp'
    with open(t, 'w') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(t, str(path))

class Robots:
    """RFC 9309-style: groups by user-agent. Applicable groups = '*' group AND every UA-specific group whose product token is a substring of `ua`.
    MOST RESTRICTIVE applies: a path is allowed only if allowed under EVERY applicable group (longest match, tie -> allow within a group). Crawl-delay = max over applicable groups."""
    def __init__(self, text, ua='*'):
        self.ua = (ua or '*').lower(); groups = []; cur = None; seen_rule = False
        for raw in text.splitlines():
            l = raw.split('#')[0].strip()
            if ':' not in l: continue
            k, v = [x.strip() for x in l.split(':', 1)]; k = k.lower()
            if k == 'user-agent':
                if cur is None or seen_rule: cur = dict(agents=[], rules=[], delay=0.0); groups.append(cur); seen_rule = False
                cur['agents'].append(v.lower())
            elif cur is None: continue
            elif k in ('disallow', 'allow'):
                seen_rule = True
                if v: cur['rules'].append((k, v))
            elif k == 'crawl-delay':
                seen_rule = True
                try: cur['delay'] = float(v)
                except ValueError: pass
        def applies(g): return any(a == '*' or (a and a in self.ua) for a in g['agents'])
        self.groups = [g for g in groups if applies(g)]
        self.matched_agents = sorted({a for g in self.groups for a in g['agents'] if a == '*' or a in self.ua})
        self.rules = [r for g in self.groups for r in g['rules']]; self.delay = max([g['delay'] for g in self.groups] + [0.0])
    @staticmethod
    def _rx(p):
        end = p.endswith('$'); p = p[:-1] if end else p
        return re.compile('^' + '.*'.join(re.escape(x) for x in p.split('*')) + ('$' if end else ''))
    @classmethod
    def _grp_allowed(cls, rules, path):
        m = [(len(p), k == 'allow') for k, p in rules if cls._rx(p).match(path)]
        if not m: return True
        L = max(x[0] for x in m)
        return any(a for l, a in m if l == L)   # longest match wins; tie -> allow
    def allowed(self, path):
        return all(self._grp_allowed(g['rules'], path) for g in self.groups)

class Http:
    def __init__(self, guard, host, delay_floor, delay, hold_path, ua, robots=None, extra_stop=None, log=print):
        self.g = guard; self.host = host; self.delay = max(delay_floor, float(delay)); self.floor = delay_floor; self.hold = hold_path; self.ua = ua
        self.robots = robots; self.extra_stop = extra_stop; self.log = log; self.last = 0.0; self.strikes = 0; self.n = 0; self.codes = {}; self.times = []
    def set_robots(self, r):
        self.robots = r
        if r and r.delay: self.delay = max(self.delay, r.delay)
    def _wait(self):
        while True:
            self.g.check()
            if self.extra_stop and os.path.exists(self.extra_stop): raise SG.Stopped('extra stopfile')
            r = self.last + self.delay - time.time()
            if r <= 0: return
            time.sleep(min(r, 0.5))
    def req(self, url, accept='*/*', robots_exempt=False):
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or u.hostname != self.host: raise Refuse('host/scheme lock: ' + url)
        if self.robots and not robots_exempt and not self.robots.allowed(u.path + ('?' + u.query if u.query else '')):
            return 'ROBOTS_DISALLOW', b''
        for att in range(4):
            code, buf = self._req1(url, accept)
            if not ((isinstance(code, str) and code.startswith('ERR:')) or code in (500, 502, 504)) or att == 3: return code, buf
            self.log('TRANSIENT', code, url[:90], 'retry', att + 1, 'backoff', 5 * 2 ** att)
            end = time.time() + 5 * 2 ** att
            while time.time() < end: self.g.check(); time.sleep(0.5)
    def _req1(self, url, accept):
        self._wait(); t0 = time.time(); self.last = t0; code = None; buf = b''
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': self.ua, 'Accept': accept}), timeout=30) as r:   # TLS verify ON (default context)
                code = r.status; buf = r.read(30 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as e: code = e.code
        except Exception as e: code = 'ERR:' + type(e).__name__
        self.n += 1; self.times.append(round(time.time() - t0, 3)); self.codes[str(code)] = self.codes.get(str(code), 0) + 1
        if code in (403, 429, 503):
            self.strikes += 1; self.log('STRIKE', self.strikes, 'HTTP', code, url[:100])
            if self.strikes >= 3:
                atomic_write(self.hold, 'HOLD 3-strike %s at %s last=%s\n' % (code, now(), url)); raise Strike('3-strike HTTP %s' % code)
        elif code == 200: self.strikes = 0
        return code, buf

def load_robots(http, host, log):
    code, buf = http.req('https://%s/robots.txt' % host, robots_exempt=True)
    if code == 404: log('robots.txt 404 -> no rules'); return Robots('', http.ua)
    if code != 200: raise Refuse('robots.txt fetch failed HTTP %s: refusing (never assume allow)' % code)
    txt = buf.decode('utf-8', 'replace'); r = Robots(txt, http.ua); log('robots.txt loaded: %d rules (groups %s), crawl-delay %s' % (len(r.rules), r.matched_agents, r.delay)); return r, txt

def write_chunk(outdir, prefix, k, recs):
    name = '%s_%04d.jsonl.gz' % (prefix, k); p = str(outdir / name); t = p + '.tmp'
    with open(t, 'wb') as raw:
        with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=6, mtime=0) as g:
            for r in recs: g.write((json.dumps(r, ensure_ascii=False) + '\n').encode())
        raw.flush(); os.fsync(raw.fileno())
    os.replace(t, p); return name
def ledger_load(p):
    d = {}
    if p.exists():
        for l in open(p, encoding='utf-8'):
            try: x = json.loads(l); d[x['id']] = x
            except Exception: pass
    return d
def ledger_add(p, d):
    with open(p, 'a', encoding='utf-8') as lf: lf.write(json.dumps(d, ensure_ascii=False) + '\n'); lf.flush(); os.fsync(lf.fileno())
def pgrep(pat):
    return [l for l in subprocess.run(['pgrep', '-af', pat], capture_output=True, text=True).stdout.splitlines() if 'pgrep' not in l and str(os.getpid()) != l.split()[0] and 'python' in ' '.join(l.split()[1:3])]
def other_collectors():
    pats = [r'nl_municipal_collect\.py (full|collect)', r'ee_t2_(collect|refetch)\.py (collect|--dry)', r'cz_sbirkapp_collect\.py (t1|t2|full)', r'id_bpk_collect\.py', r'(is_bdeild|is_bdise)_collect\.py (collect|--dry)', r'au_sa_collect\.py (collect|--dry)', r'de_.*collect.*\.py (collect|full)']
    out = []
    for p in pats: out += pgrep(p)
    return out
def reexec_env(tag):
    if os.environ.get('MALLOC_ARENA_MAX') != '2' or os.environ.get(tag) != '1':
        os.nice(10); os.execve(sys.executable, [sys.executable, '-u'] + sys.argv, dict(os.environ, MALLOC_ARENA_MAX='2', **{tag: '1'}))

def run(spec, mode, scratch=None, want=None):
    """spec: dict(label, root, prefix, host, floor, ua, discover(http,state_dir,log,want)->[items{id,...}], fetch(http,item)->(rec|None, reason), chunk_n, stop, pause, hold, memterm, cfg_path).
    mode 'collect' (production dirs) | 'dry' (scratch). Returns rc."""
    log = lambda *a: print(time.strftime('%Y-%m-%d %H:%M:%S'), '[' + spec['label'] + ']', *a, flush=True)
    base = scratch if mode == 'dry' else spec['root']; base.mkdir(parents=True, exist_ok=True)
    outdir = base / 'out'; outdir.mkdir(exist_ok=True); ledger = base / 'ledger.jsonl'; stfile = base / 'state.json'; rl = 0
    cfg = SG.load_cfg(str(spec['cfg_path']), overrides=dict(GUARD_OVR, delay_s=spec['floor']), delay_floor=spec['floor'])
    guard = SG.StrictGuard(cfg, stop_file=None if mode == 'dry' else str(spec['stop']), pause_file=str(spec['pause']), log=log)
    def state(**kw):
        s = json.load(open(stfile)) if stfile.exists() else dict(slug=spec['label'], mode=mode)
        s.update(kw); s['ts'] = now(); SG.atomic_json(str(stfile), s)
    http = Http(guard, spec['host'], spec['floor'], cfg['delay_s'], str(spec['hold'] if mode == 'collect' else base / 'HOLD_DRYRUN'), spec['ua'], extra_stop=str(base / 'STOP_DRYRUN') if mode == 'dry' else None, log=log)
    done = ledger_load(ledger); pend = []; n_ok = n_fail = 0; chunk_n = spec.get('chunk_n', 200)
    k = len([p for p in os.listdir(outdir) if p.startswith(spec['prefix']) and p.endswith('.jsonl.gz')])
    guard.start_watcher(); samples = []
    def flush():
        nonlocal pend, k
        if not pend: return
        name = write_chunk(outdir, spec['prefix'], k, pend); k += 1
        for r in pend: ledger_add(ledger, dict(id=r['law']['id'], status='ok', chunk=name))
        log('CHUNK', name, len(pend)); pend = []
    try:
        state(status='RUNNING', pid=os.getpid(), started=now())
        rob = load_robots(http, spec['host'], log); rob, rtxt = rob if isinstance(rob, tuple) else (rob, ''); http.set_robots(rob)
        atomic_write(str(base / 'robots_live.txt'), rtxt); log('effective delay', http.delay, 's (floor', spec['floor'], ')')
        items = spec['discover'](http, base, log, want)
        items = [i for i in items if done.get(i['id'], {}).get('status') not in ('ok', 'skip')]
        if want: items = items[:want]
        log('to fetch', len(items)); state(total_todo=len(items))
        for it in items:
            rec, why = spec['fetch'](http, it)
            if rec is None:
                n_fail += 1; ledger_add(ledger, dict(id=it['id'], status='skip' if why.startswith('skip:') else 'fail', reason=why)); continue
            n_ok += 1; pend.append(rec)
            if mode == 'dry' and len(samples) < 3: samples.append(rec)
            if len(pend) >= chunk_n: flush(); state(packed=len(done) + n_ok, last_id=it['id'])
        flush(); state(status='DONE_DRYRUN' if mode == 'dry' else 'BATCH_DONE', packed=len(done) + n_ok)
    except SG.MemShed as e:
        atomic_write(str(spec['memterm']), 'MEMTERM %s at %s\n' % (e, now())); flush(); state(status='MEMTERM_crash_tolerant'); log('MEMTERM', e); rl = 75
    except SG.Stopped as e:
        flush(); state(status='STOPPED'); log('STOPPED', e)
    except Strike as e:
        flush(); state(status='HOLD_3STRIKE'); log('HOLD', e); rl = 76
    except Refuse as e:
        state(status='REFUSED'); log('REFUSE', e); rl = 3
    except Exception as e:
        try: flush()
        except Exception: pass
        state(status='CRASH_resumable'); log('CRASH', type(e).__name__, e); rl = 77
    finally: guard.stop_watcher()
    log('end rc', rl, 'ok', n_ok, 'fail/skip', n_fail, 'requests', http.n, http.codes, 'maxrss_mb', round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    if mode == 'dry':
        SG.atomic_json(str(base / 'dryrun_report.json'), dict(rc=rl, ok=n_ok, fail=n_fail, requests=http.n, codes=http.codes, samples=[dict(law={k_: (v[:300] if isinstance(v, str) else v) for k_, v in s['law'].items()}, n_articles=len(s['articles']), first_article={k_: (v[:200] if isinstance(v, str) else v) for k_, v in s['articles'][0].items()} if s['articles'] else None) for s in samples]))
    return rl

def common_main(spec, argv, doc):
    """Shared CLI: collect (--i-have-cos-go or COS token) | --dry-run-ids N [--scratch D] | selftest | status"""
    cmd = argv[0] if argv else ''
    log = lambda *a: print(time.strftime('%Y-%m-%d %H:%M:%S'), '[' + spec['label'] + ']', *a, flush=True)
    root = spec['root']
    for p in (root, root / 'index', root / 'out', root / 'review', root / 'ref'): p.mkdir(parents=True, exist_ok=True)
    if cmd == 'status': print(open(root / 'state.json').read()); return 0
    if cmd == 'selftest':
        SG.load_cfg(str(spec['cfg_path']), overrides=dict(GUARD_OVR, delay_s=spec['floor']), delay_floor=spec['floor'])
        r = Robots('User-agent: *\nCrawl-delay: 10\nDisallow: /search\nDisallow: /*_admin\nAllow: /search/ok$'); assert r.delay == 10 and not r.allowed('/search') and not r.allowed('/x_admin') and r.allowed('/legislation') and r.allowed('/search/ok')
        ua = 'Mozilla/5.0 (compatible; legal-corpus-build/1.0; polite research crawler)'; t = 'User-agent: *\nDisallow: /a\n\nUser-agent: legal-corpus-build\nDisallow: /b\nCrawl-delay: 5\n\nUser-agent: otherbot\nDisallow: /\n'
        r2 = Robots(t, ua); assert not r2.allowed('/a') and not r2.allowed('/b/x') and r2.allowed('/c') and r2.delay == 5 and r2.matched_agents == ['*', 'legal-corpus-build']
        r3 = Robots('User-agent: *\nAllow: /\n\nUser-agent: legal-corpus-build\nDisallow: /\n', ua); assert not r3.allowed('/x')   # UA group more restrictive than *
        r4 = Robots('User-agent: otherbot\nUser-agent: legal-corpus-build\nDisallow: /z\n', ua); assert not r4.allowed('/z') and r4.allowed('/y'); assert Robots('', ua).allowed('/q')
        log('selftest OK (offline)'); return 0
    if cmd == 'collect':
        if any(p.exists() for p in (spec['stop'], spec['hold'])): log('REFUSE marker present', [p.name for p in (spec['stop'], spec['hold']) if p.exists()]); return 2
        if not spec['token'].exists() and '--i-have-cos-go' not in argv: log('REFUSE: no CoS GO token', spec['token']); return 3
        if pgrep(r'%s collect' % spec['script']): log('REFUSE: already running'); return 7
        oc = other_collectors()
        if len(oc) >= 2: log('REFUSE: max two collectors already running', oc); return 7
        if os.path.exists('/workspace/legal-corpora/cz_sbirkapp/FALLBACK_ONE_COLLECTOR'): log('REFUSE: FALLBACK_ONE_COLLECTOR present'); return 2
        if SG.memavail() < 4200: log('REFUSE MemAvail', SG.memavail()); return 8
        reexec_env(spec['label'].upper() + '_NICED')
        if spec['memterm'].exists(): spec['memterm'].rename(str(spec['memterm']) + '.prev_' + time.strftime('%Y%m%dT%H%M%S'))
        return run(spec, 'collect')
    if cmd == '--dry-run-ids':
        n = int(argv[1]); scratch = Path_(argv[argv.index('--scratch') + 1]) if '--scratch' in argv else Path_('/workspace/scratch/%s_dryrun_%s' % (spec['label'], time.strftime('%Y%m%dT%H%M%S')))
        if not 1 <= n <= 20: log('REFUSE: --dry-run-ids must be 1..20'); return 2
        if str(scratch.resolve()).startswith('/workspace/legal-corpora'): log('REFUSE: scratch must be outside legal-corpora'); return 2
        if len(other_collectors()) >= 2: log('REFUSE: max two collectors running'); return 7
        if SG.memavail() < 4200: log('REFUSE MemAvail', SG.memavail()); return 8
        reexec_env(spec['label'].upper() + '_NICED'); return run(spec, 'dry', scratch=scratch, want=n)
    print(doc); return 1
from pathlib import Path as Path_
