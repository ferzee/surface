from django.test import SimpleTestCase, override_settings

from .views import PUBLIC_DIR


@override_settings(DEBUG=False)
class ServePublicTraversalTests(SimpleTestCase):
    def body(self, response):
        return b''.join(response.streaming_content)

    def test_serves_files_inside_public(self):
        response = self.client.get('/app.js')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.body(response), (PUBLIC_DIR / 'app.js').read_bytes())

    def test_root_serves_index(self):
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_blocks_paths_outside_public(self):
        attacks = [
            '/../surface/settings.py',
            '/..%2fsurface/settings.py',
            '/%2e%2e/surface/settings.py',
            '/%2e%2e%2fsurface%2fsettings.py',
            '/%2e%2e/db_credentials.json',
            '/..%2fdb_credentials.json',
            '/..%2fmanage.py',
            '/avatars/..%2f..%2fapi/views.py',
            '/%2Fetc%2Fpasswd',
        ]
        for url in attacks:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_missing_file_is_404(self):
        self.assertEqual(self.client.get('/nope.html').status_code, 404)


class MovedAuthPagesTests(SimpleTestCase):
    """Sign-in and sign-up are homepage popups; the old pages redirect there."""

    def test_old_pages_redirect_to_popups(self):
        for old, new in [('/login.html', '/?login'), ('/register.html', '/?signup')]:
            with self.subTest(old=old):
                response = self.client.get(old)
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response['Location'], new)
