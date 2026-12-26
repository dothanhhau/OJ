"""Optional browser smoke test. Install Playwright and Chromium, use manage.py test scripts.classroom_browser."""
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.db import connections
from django.test import override_settings
from playwright.sync_api import expect, sync_playwright

from judge.management.commands.classroom_worker import run_next
from judge.models import CodeRun, Submission
from judge.tests import test_classroom


@override_settings(CLASSROOM_RUN_ENABLED=True, COMPRESS_ENABLED=False)
class BrowserTest(StaticLiveServerTestCase):
    host = '127.0.0.1'

    def test_run_panel(self):
        test_classroom.ClassroomTests.setUpTestData()
        self.client.force_login(test_classroom.ClassroomTests.student.user)
        cookie = self.client.session.session_key

        def query(fn):
            try:
                return fn()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as db, sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
            page = browser.new_page()
            page.set_default_timeout(8000)
            page.context.add_cookies([{
                'name': settings.SESSION_COOKIE_NAME, 'value': cookie,
                'url': self.live_server_url,
            }])
            errors = []
            page.on('pageerror', lambda err: errors.append(str(err)))
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.live_server_url)
                       else r.abort())
            page.goto(self.live_server_url + '/problem/sumab/submit')
            self.assertEqual(errors, [])
            page.wait_for_function('window.ace_source && !!window.ace_source.getValue')
            page.evaluate('window.ace_source.setValue("int main(){}")')
            page.locator('#run-stdin').fill('10 20')
            with page.expect_response('**/problems/sumab/run/') as sent:
                page.locator('[data-start]').click()
            self.assertEqual(sent.value.status, 202)
            job = db.submit(query, CodeRun.objects.get).result()
            self.assertEqual((job.source, job.stdin), ('int main(){}', '10 20'))
            with patch('judge.management.commands.classroom_worker.sandbox',
                       return_value={'status': 'OK', 'stdout': '<b>sample</b>'}):
                self.assertTrue(db.submit(query, run_next).result())
            expect(page.locator('#practice-run pre')).to_contain_text('<b>sample</b>')
            self.assertEqual(page.locator('#practice-run pre b').count(), 0)
            self.assertFalse(db.submit(query, Submission.objects.exists).result())
            page.reload()
            page.wait_for_function('window.ace_source && window.ace_source.getValue() === "int main(){}"')
            self.assertEqual(errors, [])
            browser.close()
