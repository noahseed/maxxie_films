from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import base64
import json
import unittest

import app


POSTER = '12-0123456789abcdef.jpg'
ROWS = [('Titre <Film>', -1001, 12, POSTER)]
JPEG = b'\xff\xd8' + b'x' * 20000


class DocumentTags(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.tags = []
        self.feed(body.decode('utf-8'))

    def handle_starttag(self, tag, attributes):
        self.tags.append((tag, dict(attributes)))


class CatalogueWebTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict('os.environ', {'WEB_SESSION_KEY': '42' * 32})
        self.addCleanup(env.stop)
        env.start()
        self.now = 100
        time = patch('app.time.time', return_value=self.now)
        self.addCleanup(time.stop)
        time.start()
        self.session = '__Host-tg_session=123.1000.' + app.signature('123.1000')
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / POSTER).write_bytes(JPEG)
        directory = patch('app.POSTER_DIRECTORY', self.folder)
        self.addCleanup(directory.stop)
        directory.start()

    def request(self, path, cookie=None, query=''):
        result = {}
        def start_response(status, headers):
            result.update(status=int(status.split()[0]), headers=dict(headers))
        environ = dict(REQUEST_METHOD='GET', PATH_INFO=path, QUERY_STRING=query)
        if cookie is not None:
            environ['HTTP_COOKIE'] = cookie
        body = b''.join(app.application(environ, start_response))
        return result['status'], result['headers'], body

    def test_both_pages_include_a_visible_year_and_external_script(self):
        with patch('app.member', return_value=True), patch('app.catalogue', return_value=ROWS):
            pages = [self.request('/'), self.request('/', self.session)]
        for status, _, body in pages:
            self.assertEqual(status, 200)
            self.assertIn(b'<span data-copyright-year>2026</span>', body)
            self.assertEqual(body.count(b'<script src="/copyright.js" defer></script>'), 1)
            self.assertNotIn(b'new Date().getFullYear()', body)
            self.assertNotIn(b"getElementById('copyright-year')", body)

    def test_copyright_script_is_public_without_checking_session(self):
        with patch('app.member') as member, patch('app.catalogue') as catalogue:
            status, headers, body = self.request('/copyright.js')
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'application/javascript; charset=utf-8')
        self.assertEqual(int(headers['Content-Length']), len(body))
        self.assertNotIn('Set-Cookie', headers)
        self.assertEqual(body, Path(app.__file__).with_name('copyright.js').read_bytes())
        member.assert_not_called()
        catalogue.assert_not_called()

    def test_pages_use_only_external_styles_and_scripts(self):
        with patch('app.member', return_value=True), patch('app.catalogue', return_value=ROWS):
            _, login_headers, login = self.request('/')
            _, _, catalogue = self.request('/', self.session, 'q=%22%3Cx%3E')
        self.assertIn('X-Maxxie-Indexable', login_headers)
        self.assertIn('Secure', login_headers['Set-Cookie'])
        for body in (login, catalogue):
            tags = DocumentTags(body).tags
            self.assertIn(('html', {'lang': 'fr', 'class': 'login-page' if body == login else 'catalogue-page'}), tags)
            self.assertIn(('link', {'rel': 'stylesheet', 'href': '/styles.css'}), tags)
            self.assertFalse(any(tag == 'style' or 'style' in attrs for tag, attrs in tags))
            self.assertFalse(any(tag == 'script' and not attrs.get('src') for tag, attrs in tags))
            self.assertIn(b'  <head>\n', body)
            self.assertIn(b'    <main>\n', body)
        login_tags = DocumentTags(login).tags
        self.assertTrue(any(tag == 'script' and attrs.get('data-telegram-login') == 'maxxie_films_bot'
                            for tag, attrs in login_tags))
        state = login_headers['Set-Cookie'].split('=', 1)[1].split(';', 1)[0]
        self.assertIn((app.HOST + '/auth/telegram?state=' + state).encode(), login)
        self.assertIn(b'value="&quot;&lt;x&gt;"', catalogue)
        self.assertIn(b'<script src="/posters.js" defer></script>', catalogue)
        self.assertNotIn(b'/posters.js', login)

    def test_catalogue_without_posters_does_not_request_js(self):
        with patch('app.member', return_value=True), patch('app.catalogue', return_value=[]):
            status, _, catalogue = self.request('/', self.session)
        self.assertEqual(status, 200)
        self.assertIn('Aucun film trouvé.'.encode(), catalogue)
        self.assertNotIn(b'/posters.js', catalogue)

    def test_stylesheet_and_poster_js_are_public_and_allowlisted(self):
        for path, mime in (('/styles.css', 'text/css'), ('/posters.js', 'application/javascript')):
            with self.subTest(path=path), patch('app.member') as member:
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers['Content-Type'], mime + '; charset=utf-8')
                self.assertEqual(int(headers['Content-Length']), len(body))
                self.assertEqual(body, Path(app.__file__).with_name(path[1:]).read_bytes())
                self.assertNotIn('Set-Cookie', headers)
                member.assert_not_called()
        self.assertEqual(self.request('/templates/catalogue.html')[0], 404)

    def test_initial_page_does_not_read_or_embed_image(self):
        with patch('app.member', return_value=True), patch('app.catalogue', return_value=ROWS),              patch('app.poster_batch') as batch:
            status, _, body = self.request('/', self.session, 'q=Film&page=2')
        self.assertEqual(status, 200)
        batch.assert_not_called()
        self.assertIn(b'/affiches?q=Film&amp;page=2', body)
        self.assertIn(b'Titre &lt;Film&gt;', body)
        self.assertNotIn(base64.b64encode(JPEG), body)

    def test_poster_batch_keeps_login_and_membership_checks(self):
        with patch('app.member', return_value=True) as member,              patch('app.catalogue', return_value=ROWS) as catalogue:
            self.assertEqual(self.request('/affiches')[0], 401)
            member.assert_not_called()
            catalogue.assert_not_called()
            status, headers, body = self.request('/affiches', self.session, 'q=Film&page=2')
            self.assertEqual(status, 200)
            member.assert_called_once_with(123)
            catalogue.assert_called_once_with('Film', 2)
        self.assertEqual(headers['Cache-Control'], 'private, no-store')
        self.assertEqual(headers['Content-Type'], 'application/json; charset=utf-8')
        self.assertEqual(base64.b64decode(json.loads(body)[POSTER]), JPEG)
        with patch('app.member', return_value=False), patch('app.catalogue') as catalogue:
            self.assertEqual(self.request('/affiches', self.session)[0], 403)
            catalogue.assert_not_called()

    def test_missing_and_invalid_posters_are_ignored(self):
        rows = ROWS + [('Manquant', -1001, 13, '13-0123456789abcdef.jpg'),
                       ('Invalide', -1001, 14, '../invalide.jpg')]
        with patch('app.member', return_value=True), patch('app.catalogue', return_value=rows):
            _, _, body = self.request('/affiches', self.session)
        self.assertEqual(set(json.loads(body)), {POSTER})
