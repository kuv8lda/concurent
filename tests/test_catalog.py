import os
import pathlib
import sqlite3
import tempfile
import unittest
from html.parser import HTMLParser

# The original app initialises SQLite when imported. Use an isolated test DB.
_IMPORT_DB = tempfile.TemporaryDirectory()
os.environ['CATALOG_DATABASE'] = str(pathlib.Path(_IMPORT_DB.name) / 'import.sqlite3')
from app import app, init_db


class Prices(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'td' and 'product-price' in attrs.get('class', '').split():
            self.items.append(int(attrs['data-price-kopecks']))


class CatalogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app.config.update(TESTING=True, DATABASE=pathlib.Path(tmp.name) / 'test.sqlite3')
        with app.app_context():
            init_db()
        self.client = app.test_client()

    def prices(self):
        r = self.client.get('/')
        self.assertEqual(r.status_code, 200)
        p = Prices()
        p.feed(r.get_data(as_text=True))
        return p.items

    def test_seed_catalog(self):
        self.assertEqual(self.prices(), [89000, 32000, 19000, 54000, 12000])

    def test_public_demo_changes_one_or_two_prices(self):
        before = self.prices()
        response = self.client.post('/change-prices', headers={'Origin': 'http://localhost', 'Sec-Fetch-Site': 'same-origin'})
        self.assertEqual(response.status_code, 302)
        after = self.prices()
        self.assertIn(sum(a != b for a, b in zip(before, after)), [1, 2])
        self.assertTrue(all(0 < x <= 1_000_000_000 for x in after))

    def test_cross_site_and_unexpected_fields_denied(self):
        before = self.prices()
        for headers in ({'Origin': 'https://other.invalid'}, {'Sec-Fetch-Site': 'cross-site'}, {'Sec-Fetch-Site': 'same-site'}):
            self.assertEqual(self.client.post('/change-prices', headers=headers).status_code, 403)
        for path, data in [('/change-prices?id=1', ''), ('/change-prices', 'price=-10'), ('/change-prices', '{"id":99}')]:
            self.assertEqual(self.client.post(path, data=data).status_code, 400)
        self.assertEqual(self.prices(), before)

    def test_demo_form_and_disclosure(self):
        response = self.client.get('/', headers={'Origin': 'https://other.invalid'})
        html = response.get_data(as_text=True)
        self.assertIn('Демонстрационная витрина', html)
        self.assertIn('<form method="post" action="/change-prices">', html)
        self.assertIn('Изменить цены', html)
        self.assertNotIn('Set-Cookie', response.headers)
        self.assertNotIn('Access-Control-Allow-Origin', response.headers)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')

    def test_operator_cli_changes_only_one_or_two_prices(self):
        before = self.prices()
        result = app.test_cli_runner().invoke(args=['change-prices'])
        self.assertEqual(result.exit_code, 0, result.output)
        after = self.prices()
        self.assertEqual(len(before), len(after))
        self.assertIn(sum(a != b for a, b in zip(before, after)), [1, 2])
        self.assertTrue(all(x > 0 for x in after))


if __name__ == '__main__':
    unittest.main()
