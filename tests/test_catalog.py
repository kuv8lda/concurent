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

    def test_public_mutation_is_denied(self):
        before = self.prices()
        self.assertEqual(self.client.post('/change-prices').status_code, 403)
        self.assertEqual(self.prices(), before)

    def test_public_catalog_is_disclosed_and_read_only(self):
        response = self.client.get('/', headers={'Origin': 'https://other.invalid'})
        html = response.get_data(as_text=True)
        self.assertIn('Демонстрационная витрина', html)
        self.assertNotIn('<form', html)
        self.assertNotIn('Set-Cookie', response.headers)
        self.assertNotIn('Access-Control-Allow-Origin', response.headers)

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
