"""Deployment setup: external Neon PostgreSQL over SSL instead of Render's free database."""
import os
import subprocess
from pathlib import Path

from django.test import SimpleTestCase

from config.settings import database_from_url

ROOT = Path(__file__).resolve().parent.parent
NEON_URL = (
    'postgresql://neondb_owner:secret@ep-cool-name-a1b2c3d4.ap-southeast-1.aws.neon.tech/neondb'
    '?sslmode=require&channel_binding=require'
)


class DatabaseFromUrlTests(SimpleTestCase):
    def test_neon_url_is_parsed_with_ssl(self):
        db = database_from_url(NEON_URL, 'require')
        self.assertEqual(db['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual(db['HOST'], 'ep-cool-name-a1b2c3d4.ap-southeast-1.aws.neon.tech')
        self.assertEqual(db['NAME'], 'neondb')
        self.assertEqual(db['USER'], 'neondb_owner')
        self.assertEqual(db['OPTIONS']['sslmode'], 'require')
        self.assertEqual(db['OPTIONS']['channel_binding'], 'require')
        self.assertTrue(db['CONN_HEALTH_CHECKS'])

    def test_sslmode_added_when_url_has_none(self):
        db = database_from_url('postgresql://u:p@ep-x.aws.neon.tech/neondb', 'require')
        self.assertEqual(db['OPTIONS']['sslmode'], 'require')

    def test_sslmode_in_url_wins(self):
        db = database_from_url('postgres://u:p@db.example.com/x?sslmode=verify-full', 'require')
        self.assertEqual(db['OPTIONS']['sslmode'], 'verify-full')

    def test_no_sslmode_when_empty(self):
        db = database_from_url('postgresql://u:p@localhost/x', '')
        self.assertNotIn('sslmode', db.get('OPTIONS', {}))

    def test_sqlite_url_gets_no_sslmode(self):
        db = database_from_url('sqlite:///tmp/x.sqlite3', 'require')
        self.assertEqual(db['ENGINE'], 'django.db.backends.sqlite3')
        self.assertNotIn('OPTIONS', db)


class RenderBlueprintTests(SimpleTestCase):
    def setUp(self):
        self.text = (ROOT / 'render.yaml').read_text()

    def test_no_render_database(self):
        self.assertNotIn('\ndatabases:', self.text)
        self.assertNotIn('fromDatabase', self.text)

    def test_database_url_is_asked_for(self):
        self.assertIn('- key: DATABASE_URL\n        sync: false', self.text)

    def test_sslmode_require(self):
        self.assertIn('- key: DATABASE_SSLMODE\n        value: "require"', self.text)


class BuildScriptTests(SimpleTestCase):
    def test_build_stops_on_render_without_database_url(self):
        env = {k: v for k, v in os.environ.items() if k != 'DATABASE_URL'}
        env['RENDER'] = 'true'
        result = subprocess.run(
            ['bash', str(ROOT / 'build.sh')], cwd=ROOT, env=env,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn('DATABASE_URL is not set', result.stderr)
        self.assertNotIn('Installing', result.stdout)
