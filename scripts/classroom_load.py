"""Concurrent Django request and database test only. No external service or student code runs."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connections
from django.test import Client, TransactionTestCase, override_settings

from judge.management.commands.classroom_worker import run_next
from judge.models import CodeRun, Profile, Submission
from judge.tests import test_classroom


@override_settings(CLASSROOM_RUN_ENABLED=True)
class ConcurrentRunTest(TransactionTestCase):
    def test_fifty_accounts(self):
        fixture = test_classroom.ClassroomTests
        fixture.setUpTestData()
        count = 50
        barrier = Barrier(count, timeout=45)
        clients = []
        for index in range(count):
            user = User.objects.create_user(username=f'pupil{index}')
            profile = Profile.objects.create(user=user, language=fixture.lang)
            profile.organizations.add(fixture.org)
            client = Client()
            client.force_login(user)
            clients.append(client)

        def submit(index):
            try:
                barrier.wait()
                start = monotonic()
                response = clients[index].post(
                    fixture.run_url, {'source': 'int main(){}', 'stdin': str(index), 'language': 'CPP17'},
                    content_type='application/json',
                )
                self.assertEqual(response.status_code, 202)
                return response.json()['url'], monotonic() - start
            finally:
                connections.close_all()

        def consume():
            try:
                while run_next():
                    pass
            finally:
                connections.close_all()

        with ThreadPoolExecutor(count) as pool:
            results = list(pool.map(submit, range(count)))
        print('Django queue admission p95: %.3fs' % sorted(seconds for _, seconds in results)[47])
        self.assertEqual(CodeRun.objects.count(), count)
        self.assertEqual(len({url for url, _ in results}), count)
        with patch('judge.management.commands.classroom_worker.sandbox',
                   side_effect=lambda job: {'status': 'OK', 'stdout': job.stdin}) as mocked:
            with ThreadPoolExecutor(4) as pool:
                consumers = [pool.submit(consume) for _ in range(4)]
                for consumer in consumers:
                    consumer.result()
            self.assertEqual(mocked.call_count, count)
        for index, (url, _) in enumerate(results):
            response = clients[index].get(url)
            self.assertEqual(response.json()['result']['stdout'], str(index))
            self.assertEqual(clients[index - 1].get(url).status_code, 404)
        self.assertEqual(CodeRun.objects.filter(state='done', source='', stdin='').count(), count)
        self.assertFalse(Submission.objects.exists())
