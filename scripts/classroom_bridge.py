"""Exercise Django, Bridge, a pinned local Judge and MySQL on a disposable GitHub runner."""
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from django.db import connection
from django.test import TransactionTestCase, override_settings

from judge.models import Judge, Problem, Submission
from judge.tests import test_classroom
from scripts.classroom_fixtures import generate

BRIDGE = """
import os
os.environ['DJANGO_SETTINGS_MODULE'] = 'dmoj.settings'
from django.conf import settings
assert settings.DATABASES['default']['HOST'] == '127.0.0.1'
assert settings.DATABASES['default']['NAME'] == 'dmoj'
settings.DATABASES['default']['NAME'] = 'test_dmoj'
settings.BRIDGED_DJANGO_ADDRESS = [('127.0.0.1', 19998)]
settings.BRIDGED_JUDGE_ADDRESS = [('127.0.0.1', 19999)]
import django
django.setup()
from judge.bridge.daemon import judge_daemon
judge_daemon()
"""


def stop(child):
    child.terminate()
    try:
        child.wait(timeout=6)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


@override_settings(BRIDGED_DJANGO_CONNECT=('127.0.0.1', 19998))
class LiveGrading(TransactionTestCase):
    def test_persisted_grade(self):
        self.assertEqual(os.environ.get('GITHUB_ACTIONS'), 'true')
        self.assertEqual(connection.settings_dict['NAME'], 'test_dmoj')
        self.assertEqual(connection.settings_dict['HOST'], '127.0.0.1')
        fixtures = test_classroom.ClassroomTests
        fixtures.setUpTestData()
        self.client.force_login(fixtures.student.user)
        secret = secrets.token_hex(24)
        Judge.objects.update(auth_key=secret, online=False)
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        generate(root)
        settings_path = root / 'private.yml'
        settings_path.write_text(json.dumps({
            'judge_version': 2, 'id': 'mock', 'key': secret, 'runtime': {'g++17': '/usr/bin/g++'},
            'problem_storage_globs': [{'id': fixtures.problem.effective_storage, 'glob': str(root / '*')}],
        }))
        bridge = subprocess.Popen([sys.executable, '-c', BRIDGE])
        self.addCleanup(stop, bridge)
        time.sleep(3)
        judge = subprocess.Popen([os.environ['JUDGE_PYTHON'], '-m', 'dmoj', '127.0.0.1', '-p', '19999',
                                  '-c', str(settings_path), '-e', 'CPP17', '--no-ansi'], cwd='pinned-judge')
        self.addCleanup(stop, judge)
        for _ in range(90):
            self.assertIsNone(bridge.poll(), 'Bridge stopped')
            self.assertIsNone(judge.poll(), 'Judge stopped')
            if Judge.objects.filter(online=True, runtimes=fixtures.lang).exists():
                break
            time.sleep(0.5)
        else:
            self.fail('Judge did not announce CPP17')
        for code in ('schooladd', 'schoolfunc'):
            problem = Problem.objects.create(
                code=code, group=fixtures.problem.group, time_limit=2, name=code, points=100, memory_limit=65536,
                organization=fixtures.org, is_organization_private=True, is_public=True, is_manually_managed=True,
            )
            problem.allowed_languages.add(fixtures.lang)
            source = (root / code / 'tests' / 'cpp17' / 'main.cpp').read_text()
            wrong = source.replace('return 1LL * a * b;', 'return 42;').replace(
                'cout << xuLy(a, b);', 'cout << 1LL * a * b;',
            ) if code == 'schoolfunc' else 'int main(){}'
            for program, expected in [(source, 'AC'), (wrong, 'WA'), ('int main(', 'CE')]:
                previous = Submission.objects.count()
                response = self.client.post(f'/problem/{code}/submit', {
                    'source': program, 'language': fixtures.lang.pk,
                })
                self.assertEqual(response.status_code, 302)
                self.assertEqual(Submission.objects.count(), previous + 1)
                submission = Submission.objects.latest('pk')
                for _ in range(160):
                    submission.refresh_from_db()
                    if submission.result:
                        break
                    time.sleep(0.25)
                print(code, expected, submission.status, submission.result, submission.test_cases.count(), flush=True)
                self.assertEqual(submission.result, expected, str(submission.error)[:350])
                if expected == 'AC':
                    self.assertEqual(submission.points, 100)
                    self.assertEqual(submission.test_cases.filter(status='AC').count(), 50)
