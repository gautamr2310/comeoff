"""Add one place photo to the library.

  python3 place_photo.py status --app <main checkout>      rides with a photo, days of stock, what is queued
  python3 place_photo.py add <ride_id> <image file> --credit "Name" --licence "CC BY-SA 4.0" --source <file page URL> [--pos "50% 50%"] [--about "..."]
  python3 place_photo.py fetch <ride_id>                   download the queued photo (photos/queue.json) from Wikimedia Commons, then add it
Only Gautam's own photos, or Commons files under CC BY, CC BY-SA, CC0 or public domain that really show the place.
"""
import argparse, json, pathlib, re, subprocess, urllib.parse
from PIL import Image
R = pathlib.Path(__file__).resolve().parent / 'photos'
load = lambda n: json.loads((R / n).read_text())
save = lambda n, d: (R / n).write_text(json.dumps(d, indent=1, ensure_ascii=False) + '\n')
OK = re.compile(r'^(CC BY(-SA)? \d\.\d|CC0.*|Public domain)$', re.I)


def add(ride, img, credit, licence, source, pos='50% 50%', about=''):
    if not OK.match(licence):
        raise SystemExit(f'licence not allowed: {licence}')
    im = Image.open(img).convert('RGB'); w, h = im.size
    if min(w, h) < 700:
        raise SystemExit(f'too small: {w}x{h}')
    k = max(1440 / h, 1620 / w)   # covers the 1080x960 photo area at 1.5x
    im.resize((round(w * k), round(h * k)), Image.LANCZOS).save(R / 'places' / f'{ride}.jpg', quality=90)
    d = load('places.json'); d[ride] = dict(credit=credit, licence=licence, source=source, pos=pos, about=about); save('places.json', d)
    q = load('queue.json'); q.pop(ride, None); save('queue.json', q)
    print('added', ride)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='c', required=True)
    s = sp.add_parser('status'); s.add_argument('--app', required=True)
    f = sp.add_parser('fetch'); f.add_argument('ride')
    a = sp.add_parser('add'); a.add_argument('ride'); a.add_argument('img')
    for k in ('credit', 'licence', 'source'): a.add_argument('--' + k, required=True)
    a.add_argument('--pos', default='50% 50%'); a.add_argument('--about', default='')
    x = ap.parse_args()
    if x.c == 'status':
        from pick import app_data, load_hist
        used = load_hist()['rides']; have = load('places.json'); ids = [d['id'] for d in app_data(x.app)[0]]
        print(json.dumps({'with_photo': sorted(have), 'never_posted_with_photo': [i for i in ids if i in have and i not in used],
                          'queued': sorted(load('queue.json')), 'no_photo_yet': [i for i in ids if i not in have]}, indent=1))
    elif x.c == 'add':
        add(x.ride, x.img, x.credit, x.licence, x.source, x.pos, x.about)
    else:
        q = load('queue.json')[x.ride]; out = f'/tmp/{x.ride}.img'
        u = 'https://commons.wikimedia.org/wiki/Special:FilePath/' + urllib.parse.quote(q['file']) + '?width=1920'
        r = subprocess.run(['curl', '-sSfL', '-m', '60', '-A', 'ComeOffPosts/1.0 (https://comeoff.in)', '-o', out, u])
        if r.returncode:
            raise SystemExit('Commons not reachable from here (network settings) or busy; see PLAYBOOK.md')
        add(x.ride, out, q['credit'], q['licence'], q['source'])
