"""Pick today's Instagram content for ComeOff and keep a history so nothing repeats too soon.

  python3 pick.py brief  --app <main checkout>   -> prints today's brief as JSON (nothing is written)
  python3 pick.py record --date YYYY-MM-DD --ride <id> --topic "<post 2 topic>" --kind <feature|fact|tip|list> [--commit <sha>]

The brief holds: the ride to spotlight (least recently featured of the app's destinations, with all its researched
data), app changes on main since the last feature post, recent post-2 topics to avoid, and a pool of facts and
tips taken from the app's own research notes. Every fact in a post must come from this brief.
"""
import argparse, datetime as dt, json, pathlib, random, re, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
HIST = HERE / 'history.json'


def load_hist():
    if HIST.exists():
        return json.loads(HIST.read_text())
    return {'rides': {}, 'posts': [], 'last_feature_commit': None}


def app_data(app):
    src = (pathlib.Path(app) / 'www' / 'index.html').read_text()
    a = src.index('const DEST=[')
    b = src.index('].map(', a)
    rows = src[a + len('const DEST='):b + 1]
    m = re.search(r'^const RES=(\{.*\});\s*$', src, re.M)
    js = ('const rows=' + rows + ';const res=' + m.group(1) + ';'
          "process.stdout.write(JSON.stringify({rows,res}))")
    out = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    keys = ['id', 'name', 'lat', 'lon', 'tags', 'arrive', 'stay_hours', 'scenery', 'road', 'blurb', 'note']
    dests = [dict(zip(keys, r)) for r in d['rows']]
    return dests, d['res']


def feature_commits(app, since):
    rng = f'{since}..HEAD' if since else '-15'
    try:
        log = subprocess.run(['git', '-C', str(app), 'log', '--no-merges', '--format=%H%x09%cs%x09%s', *( [rng] if since else ['-15'])],
                             capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        log = subprocess.run(['git', '-C', str(app), 'log', '--no-merges', '-15', '--format=%H%x09%cs%x09%s'],
                             capture_output=True, text=True).stdout
    out = []
    for line in log.splitlines():
        sha, date, subj = line.split('\t', 2)
        if re.search(r'(?i)^(merge|wip|revert)|\btest(s)?\b only|typo', subj):
            continue
        out.append({'sha': sha, 'date': date, 'subject': subj})
    return out


def brief(args):
    h = load_hist()
    dests, res = app_data(args.app)
    order = {d['id']: i for i, d in enumerate(dests)}
    # only rides that have a photo of the place (photos/places.json): every ride post shows the real location
    photos = json.loads((HERE / 'photos' / 'places.json').read_text())
    ride = sorted([d for d in dests if d['id'] in photos], key=lambda d: (h['rides'].get(d['id'], ''), order[d['id']]))[0]
    today = dt.date.today()
    recent = [p for p in h['posts'] if p.get('date', '') >= str(today - dt.timedelta(days=21))]
    rnd = random.Random(str(today))
    pool = []
    for d in dests:
        r = res.get(d['id'], {})
        for w in r.get('warn', []):
            pool.append({'place': d['name'], 'type': 'warning', 'text': w, 'sources': [s[0] for s in r.get('src', [])][:2]})
        for p in r.get('photo', []):
            pool.append({'place': d['name'], 'type': 'photo spot', 'text': f'{p[0]}: {p[1]}', 'sources': [s[0] for s in r.get('src', [])][:2]})
        for b in r.get('bk', []):
            pool.append({'place': d['name'], 'type': 'breakfast', 'text': f'{b[0]} ({b[1]}): {b[3]}', 'sources': [s[0] for s in r.get('src', [])][:2]})
        if r.get('season'):
            pool.append({'place': d['name'], 'type': 'season', 'text': r['season'], 'sources': []})
    used = ' '.join(p.get('topic', '') for p in recent).lower()
    pool = [p for p in pool if p['place'].lower() not in used and p['place'] != ride['name']]
    rnd.shuffle(pool)
    commits = feature_commits(args.app, h.get('last_feature_commit'))
    if not h.get('last_feature_commit'):
        commits = commits[:6]
    out = {
        'date': str(today),
        'ride': {**ride, 'research': res.get(ride['id'], {})},
        'ride_never_featured_left': sum(1 for d in dests if d['id'] not in h['rides']),
        'new_app_changes': commits,
        'place_photos': {k: v.get('about', '') for k, v in photos.items()},
        'recent_post2': [{'date': p['date'], 'kind': p.get('kind'), 'topic': p.get('topic')} for p in recent],
        'fact_pool': pool[:40],
        'all_destinations': [{'id': d['id'], 'name': d['name'], 'tags': d['tags'], 'stay_hours': d['stay_hours']} for d in dests],
    }
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


def record(args):
    h = load_hist()
    h['rides'][args.ride] = args.date
    h['posts'].append({'date': args.date, 'kind': args.kind, 'topic': args.topic, 'ride': args.ride})
    h['posts'] = h['posts'][-120:]
    if args.commit:
        h['last_feature_commit'] = args.commit
    HIST.write_text(json.dumps(h, indent=1, ensure_ascii=False) + '\n')
    print('recorded', args.date, args.ride, args.kind)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    b = sp.add_parser('brief'); b.add_argument('--app', required=True)
    r = sp.add_parser('record')
    for k in ['date', 'ride', 'topic', 'kind']:
        r.add_argument('--' + k, required=True)
    r.add_argument('--commit')
    a = ap.parse_args()
    brief(a) if a.cmd == 'brief' else record(a)
