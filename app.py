"""Catalogue web privé, servi derrière Nginx."""
import hashlib
import hmac
import html
import json
import os
import secrets
import re
import base64
from pathlib import Path
import time
from http.cookies import SimpleCookie, CookieError
from urllib.request import urlopen
import logging
import unicodedata
from http import HTTPStatus
from urllib.parse import parse_qs, urlencode

import psycopg


HOST = 'https://maxxiefilms.rondeau-cameira.fr'
FIELDS = {'id', 'first_name', 'last_name', 'username', 'photo_url', 'auth_date'}
COOKIE_FLAGS = '; Path=/; Secure; HttpOnly; SameSite=Lax'
POSTER_DIRECTORY = Path('/var/cache/maxxie-films-web')
POSTER_NAME = re.compile(r'[0-9]+-[a-f0-9]{16}\.jpg')
POSTER_LIMIT = 1024 * 1024



def signature(value):
    return hmac.new(bytes.fromhex(os.environ['WEB_SESSION_KEY']), value.encode(), 'sha256').hexdigest()


def telegram_identity(args, now):
    data = {key: values[0] for key, values in args.items() if key in FIELDS}
    check = '\n'.join(f'{key}={data[key]}' for key in sorted(data))
    key = hashlib.sha256(os.environ['BOT_TOKEN'].encode()).digest()
    expected = hmac.new(key, check.encode(), 'sha256').hexdigest()
    digest = args.get('hash', [''])[0]
    if not digest.isascii() or not hmac.compare_digest(expected, digest):
        raise ValueError
    user = int(data['id'])
    if user <= 0 or not -15 <= now - int(data['auth_date']) <= 180:
        raise ValueError
    return user


def member(user):
    params = urlencode({'user_id': user, 'chat_id': os.environ.get('CHANNEL_ID', '@maxxie_films')})
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN']}/getChatMember?{params}"
    with urlopen(url, timeout=4) as response:
        info = json.load(response)['result']
    return info['status'] in {'member', 'administrator', 'creator'} or (
        info['status'] == 'restricted' and info.get('is_member') is True)


def catalogue(query, page):
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', query.casefold())
                         if not unicodedata.combining(c))
    with psycopg.connect('dbname=maxxie_films connect_timeout=3 options=-cstatement_timeout=3000') as db:
        return db.execute("""
            SELECT title, channel_id, message_id, poster FROM public.web_catalogue
            WHERE strpos(search_title, %s) > 0 OR %s = ''
            ORDER BY search_title, title, id LIMIT 25 OFFSET %s
        """, (normalized, normalized, (page - 1) * 24)).fetchall()


PAGE_BACKGROUND = """<style>
body::before {
    content: "";
    position: fixed;
    inset: 0;
    z-index: -1;
    background: url('/space-background.webp') center / cover no-repeat;
}
</style>"""

FOOTER = """<footer style="text-align:center;padding:1.5rem 1rem">
<a href="https://www.rondeau-cameira.fr" target="_blank" rel="noopener noreferrer" style="color:#ffbe83">
© <span data-copyright-year>2026</span> Sébastien Rondeau Cameira</a>
</footer>
<script src="/copyright.js" defer></script>"""



def poster_batch(rows):
    posters = {}
    for _, _, _, filename in rows[:24]:
        if not filename or not POSTER_NAME.fullmatch(filename) or filename in posters:
            continue
        try:
            with (POSTER_DIRECTORY / filename).open('rb') as image:
                data = image.read(POSTER_LIMIT + 1)
        except OSError:
            continue
        if data.startswith(b"\xff\xd8") and len(data) <= POSTER_LIMIT:
            posters[filename] = base64.b64encode(data).decode('ascii')
    return posters


POSTERS_SCRIPT = """
<script>
(() => {
    const catalogue = document.querySelector('[data-poster-batch]');
    if (!catalogue) return;
    let pending;
    const fetchPosters = () => pending ||= fetch(catalogue.dataset.posterBatch, {
        credentials: 'same-origin'
    }).then(response => {
        if (!response.ok) throw new Error('Affiches indisponibles');
        return response.json();
    });
    const load = async placeholder => {
        try {
            const posters = await fetchPosters();
            const jpeg = posters[placeholder.dataset.poster];
            if (typeof jpeg !== 'string') return;
            const image = new Image(500, 750);
            image.alt = '';
            image.decoding = 'async';
            image.onload = () => placeholder.replaceWith(image);
            image.src = 'data:image/jpeg;base64,' + jpeg;
        } catch { /* Conserver le texte de remplacement. */ }
    };
    const placeholders = catalogue.querySelectorAll('[data-poster]');
    if (!('IntersectionObserver' in window)) {
        placeholders.forEach(load);
        return;
    }
    const observer = new IntersectionObserver(entries => {
        entries.forEach(entry => {
            if (!entry.isIntersecting) return;
            observer.unobserve(entry.target);
            load(entry.target);
        });
    }, {rootMargin: '200px'});
    placeholders.forEach(placeholder => observer.observe(placeholder));
})();
</script>
"""


def render(query, page, rows):
    def link(number, label):
        url = '?' + urlencode({'q': query, 'page': number})
        return f'<a href="{html.escape(url)}">{label}</a>'

    cards = []
    for title, channel, message, poster in rows[:24]:
        poster_attribute = (
            f' data-poster="{html.escape(poster)}"' if poster and POSTER_NAME.fullmatch(poster) else ''
        )
        artwork = f'<span class="missing"{poster_attribute}>Affiche indisponible</span>'
        cards.append(f'<li><a href="https://t.me/c/{str(channel)[4:]}/{message}">'
                     f'{artwork}<span class="title">{html.escape(title)}</span></a></li>')
    items = ''.join(cards)
    batch_url = html.escape('/affiches?' + urlencode({'q': query, 'page': page}))
    has_posters = any(poster and POSTER_NAME.fullmatch(poster) for _, _, _, poster in rows[:24])
    results = (
        f'<ul data-poster-batch="{batch_url}">{items}</ul>' if has_posters else
        f'<ul>{items}</ul>' if items else '<p>Aucun film trouvé.</p>'
    )
    poster_script = POSTERS_SCRIPT if has_posters else ''
    nav = (link(page - 1, '← Précédent') if page > 1 else '')
    if len(rows) > 24 and page < 1000:
        nav += link(page + 1, 'Suivant →')
    return f"""<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Maxxie Films — Catalogue</title>
<link rel="icon" href="/favicon.ico">
{PAGE_BACKGROUND}
<style>
*{{box-sizing:border-box}}body{{isolation:isolate;margin:0;background:#15151b;color:#f8f4ed;font:1rem system-ui}}
main{{max-width:56rem;margin:auto;padding:4rem 1.25rem}}h1{{font-size:clamp(3rem,10vw,6rem);margin:0;line-height:1}}
small,a{{color:#ffbe83}}p,label{{color:#dad3cb}}form{{margin:2rem 0}}label{{display:block;margin-bottom:.5rem}}
input,button{{font:inherit;padding:.75rem;border-radius:.5rem;border:1px solid #65606a}}
input{{width:min(100%,26rem);background:#22222a;color:white;margin-bottom:.5rem}}button{{background:#ffbe83;color:#171219;cursor:pointer}}
ul{{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:.6rem}}
li{{background:#22222a;border-radius:.5rem;overflow:hidden;overflow-wrap:anywhere}}
li a{{display:block;height:100%;color:inherit;text-decoration:none}}li a:hover .title{{color:#ffbe83}}
li a:focus-visible{{outline:3px solid #ffbe83;outline-offset:-3px}}
li img,.missing{{display:block;width:100%;height:auto;aspect-ratio:2/3;object-fit:contain;background:#292832}}
.missing{{display:grid;place-items:center}}.title{{display:block;padding:1rem}}nav{{display:flex;gap:1rem;margin-top:1.5rem}}
</style>
<main><form method="post" action="/logout" style="margin:0 0 1rem"><button>Se déconnecter</button></form><small>CATALOGUE PRIVÉ</small><h1>Maxxie Films</h1>
<p>Sélectionnez un film pour ouvrir sa publication dans Telegram.</p>
<form method="get"><label for="q">Titre du film</label>
<input id="q" name="q" value="{html.escape(query)}" maxlength="120" placeholder="Ex. Matrix">
<button>Rechercher</button></form>{results}<nav aria-label="Pagination">{nav}</nav></main>{FOOTER}{poster_script}</html>"""


class Request:
    def __init__(self, environ, start_response):
        self.environ = environ
        self.start_response = start_response
        self.path = environ['PATH_INFO']
        self.query = environ['QUERY_STRING']

    def reply(self, status, body='', cookies=(), location=None, indexable=False,
              content_type='text/html; charset=utf-8', cache_control=None):
        body = body.encode('utf-8')
        headers = [('Content-Type', content_type),
                   ('Content-Length', str(len(body)))]
        if cache_control:
            headers.append(('Cache-Control', cache_control))
        if indexable:
            headers.append(('X-Maxxie-Indexable', 'yes'))
        headers.extend(('Set-Cookie', cookie + COOKIE_FLAGS) for cookie in cookies)
        if location:
            headers.append(('Location', location))
        self.start_response(f'{status} {HTTPStatus(status).phrase}', headers)
        return [body]

    def cookie(self, name):
        try:
            item = SimpleCookie(self.environ.get('HTTP_COOKIE', '')).get(name)
            return item.value if item else ''
        except CookieError:
            return ''

    def login_page(self):
        state = secrets.token_urlsafe(32)
        return self.reply(200, f"""<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Maxxie Films</title>
<link rel="icon" href="/favicon.ico">
{PAGE_BACKGROUND}
<style>body{{isolation:isolate;background:#15151b;color:#f8f4ed;font:1rem system-ui;margin:0}}main{{max-width:36rem;margin:12vh auto;padding:1.5rem}}h1{{font-size:3rem}}</style>
<main><h1>Maxxie Films</h1><p>Connectez-vous avec Telegram pour ouvrir le catalogue réservé aux membres du canal.</p>
<script async src="https://telegram.org/js/telegram-widget.js?22" data-telegram-login="maxxie_films_bot"
data-size="large" data-auth-url="{HOST}/auth/telegram?state={state}"></script>
</main>{FOOTER}</html>""", (f'__Host-tg_state={state}; Max-Age=300',), indexable=self.path == '/' and not self.query)

    def callback(self, query):
        try:
            args = parse_qs(query, max_num_fields=16)
            state = self.cookie('__Host-tg_state')
            supplied = args.get('state', [''])[0]
            if not state or not supplied.isascii() or not hmac.compare_digest(state, supplied):
                raise ValueError
            user = telegram_identity(args, time.time())
        except (KeyError, ValueError):
            return self.reply(403, 'Connexion invalide ou expirée. <a href="/">Réessayer</a>')
        payload = f'{user}.{int(time.time()) + 900}'
        return self.reply(303, cookies=('__Host-tg_state=; Max-Age=0',
                   f'__Host-tg_session={payload}.{signature(payload)}; Max-Age=900'), location='/')

    def do_POST(self):
        origin = self.environ.get('HTTP_ORIGIN')
        # Referrer-Policy can suppress the Origin of a form POST.
        same_origin = origin == HOST or (
            origin in (None, 'null') and self.environ.get('HTTP_SEC_FETCH_SITE') == 'same-origin'
        )
        if self.path == '/logout' and not self.query and same_origin:
            return self.reply(303, cookies=('__Host-tg_session=; Max-Age=0',), location='/')
        else:
            return self.reply(403)

    def do_GET(self):
        if self.path == '/copyright.js':
            script = Path(__file__).with_name('copyright.js').read_text(encoding='utf-8')
            return self.reply(200, script, content_type='application/javascript; charset=utf-8')
        if self.path == '/auth/telegram':
            return self.callback(self.query)
        if self.path not in ('/', '/affiches'):
            return self.reply(404)
        is_poster_batch = self.path == '/affiches'
        try:
            user, expiry, mac = self.cookie('__Host-tg_session').split('.')
            if not mac.isascii() or not hmac.compare_digest(signature(f'{user}.{expiry}'), mac):
                raise ValueError
            if int(expiry) <= time.time():
                raise ValueError
            user = int(user)
        except ValueError:
            if is_poster_batch:
                return self.reply(401, cache_control='private, no-store')
            return self.login_page()
        try:
            allowed = member(user)
        except (OSError, ValueError, KeyError):
            return self.reply(503, 'Vérification Telegram temporairement indisponible.')
        if not allowed:
            return self.reply(403, 'Ce catalogue est réservé aux membres du canal. '
                       '<a href="https://t.me/maxxie_films_bot">Ouvrir le bot</a>.')
        try:
            args = parse_qs(self.query, max_num_fields=8)
            query = args.get('q', [''])[0].strip()[:120]
            page = int(args.get('page', ['1'])[0])
            if not 1 <= page <= 1000:
                raise ValueError
        except ValueError:
            return self.reply(400)
        try:
            rows = catalogue(query, page)
            if is_poster_batch:
                return self.reply(200, json.dumps(poster_batch(rows)),
                                  content_type='application/json; charset=utf-8',
                                  cache_control='private, no-store')
            body = render(query, page, rows)
        except psycopg.Error:
            logging.error('Catalogue PostgreSQL indisponible')
            return self.reply(503, 'Catalogue temporairement indisponible')
        return self.reply(200, body)


def application(environ, start_response):
    request = Request(environ, start_response)
    method = environ['REQUEST_METHOD']
    if method == 'GET':
        return request.do_GET()
    if method == 'POST':
        return request.do_POST()
    return request.reply(501)
