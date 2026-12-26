import hashlib
import io
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from judge.management.commands.classroom_worker import run_next
from judge.models import CodeRun, Contest, ContestParticipation, ContestProblem, ExamPolicy, ExamSession, Homework, \
    Judge, Language, Organization, Problem, ProblemGroup, Profile, Submission
from judge.views.classroom import roster, workbook


@override_settings(CLASSROOM_RUN_ENABLED=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ClassroomTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lang = Language.objects.create(key='CPP17', name='C++17', ace='c_cpp', extension='cpp')
        cls.org = Organization.objects.create(name='Lớp 6', slug='lop6', short_name='6')
        cls.student, cls.teacher, cls.other = [
            Profile.objects.create(user=User.objects.create_user(username=name), language=cls.lang)
            for name in ['pupil', 'teacher', 'other']
        ]
        cls.org.admins.add(cls.teacher)
        cls.student.organizations.add(cls.org)
        cls.problem = Problem.objects.create(
            code='sumab', group=ProblemGroup.objects.create(name='group', full_name='Group'), time_limit=1,
            name='Sum', points=100, memory_limit=65536, organization=cls.org, is_organization_private=True,
            is_public=True, is_manually_managed=True,
        )
        cls.problem.allowed_languages.add(cls.lang)
        judge = Judge.objects.create(name='mock', online=True, storages=[cls.problem.effective_storage])
        judge.runtimes.add(cls.lang)
        cls.run_url = reverse('classroom_run', args=['sumab'])
        cls.class_url = reverse('classroom', args=['lop6'])
        cls.submit_url = reverse('problem_submit', args=['sumab'])

    def setUp(self):
        self.client.force_login(self.student.user)

    def run_code(self, **data):
        return self.client.post(self.run_url, {'source': 'int main(){}', 'language': 'CPP17', **data},
                                content_type='application/json')

    def test_editor(self):
        self.assertContains(self.client.get(self.submit_url), 'practice-run')
        self.assertContains(self.client.get('/problem/sumab'), 'classroom-run.js')

    def test_isolated_queue(self):
        reply = self.run_code(stdin='3 4')
        self.assertEqual(reply.status_code, 202)
        url = reply.json()['url']
        self.assertEqual(self.run_code().status_code, 429)
        with patch('judge.management.commands.classroom_worker.sandbox', return_value={'status': 'OK', 'stdout': '7'}):
            self.assertTrue(run_next())
            self.assertFalse(run_next())
        self.assertEqual(self.client.get(url).json()['result']['stdout'], '7')
        self.assertFalse(Submission.objects.exists())
        self.assertEqual(CodeRun.objects.get().source, '')
        self.client.force_login(self.other.user)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_cancel(self):
        url = self.run_code().json()['url']
        self.assertEqual(self.client.delete(url).status_code, 200)
        self.assertFalse(run_next())
        self.assertEqual(self.client.delete(url).status_code, 409)

    def test_bad_input(self):
        for case in [{'stdin': 'ế' * 30000}, {'source': ''}, {'language': 'PY3'}, {'stdin': []}]:
            self.assertEqual(self.run_code(**case).status_code, 400)
        self.assertEqual(self.client.get(self.run_url).status_code, 405)
        self.assertFalse(CodeRun.objects.exists())

    def test_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.student.user)
        self.assertEqual(client.post(self.run_url, {}).status_code, 403)

    def test_worker_unavailable(self):
        url = self.run_code().json()['url']
        with patch('judge.management.commands.classroom_worker.sandbox', side_effect=FileNotFoundError):
            run_next()
        self.assertEqual(self.client.get(url).json()['state'], 'failed')
        self.assertFalse(Submission.objects.exists())

    def test_quota(self):
        CodeRun.objects.bulk_create([CodeRun(user=self.student, problem=self.problem, state='done') for _ in range(20)])
        self.assertEqual(self.run_code().status_code, 429)

    @override_settings(CLASSROOM_RUN_ENABLED=False)
    def test_disabled(self):
        self.assertEqual(self.run_code().status_code, 403)
        self.assertNotContains(self.client.get(self.submit_url), 'practice-run')

    def test_class_separation(self):
        self.client.force_login(self.other.user)
        self.assertEqual(self.run_code().status_code, 403)
        self.assertEqual(self.client.get(self.class_url).status_code, 403)

    def test_homework(self):
        due = (timezone.now() + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        data = {'problem': self.problem.code, 'due': due}
        self.assertEqual(self.client.post(self.class_url, data).status_code, 403)
        self.client.force_login(self.teacher.user)
        self.assertEqual(self.client.post(self.class_url, data).status_code, 302)
        Homework.objects.update(due=timezone.now() - timedelta(seconds=1))
        self.assertContains(self.client.get(self.class_url), 'Quá hạn')
        for result in ['WA', 'AC']:
            Submission.objects.create(user=self.student, problem=self.problem, language=self.lang,
                                      result=result, status='D')
        self.assertContains(self.client.get(self.class_url), 'AC trễ')
        response = self.client.get(self.class_url + '?export=1')
        rows = list(load_workbook(io.BytesIO(response.content)).active.values)
        self.assertEqual(rows[1], ('pupil', 'AC trễ', '1/1'))
        self.client.force_login(self.student.user)
        self.assertNotContains(self.client.get(self.class_url), 'Xuất Excel')

    def test_import(self):
        def submit():
            upload = SimpleUploadedFile('list.csv', 'username,fullname\nminh,Minh An'.encode())
            return self.client.post(self.class_url, {'roster': '1', 'students': upload})

        self.client.force_login(self.teacher.user)
        self.assertEqual(submit().status_code, 403)
        self.teacher.user.user_permissions.add(Permission.objects.get(codename='add_user'))
        response = submit()
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        account = self.org.members.get(user__username='minh')
        sheet = load_workbook(io.BytesIO(response.content)).active
        self.assertTrue(account.user.check_password(sheet['C2'].value))
        self.assertEqual(submit().status_code, 400)

    def test_import_excel(self):
        content = workbook('test', [['username', 'fullname'], ['a01', 'Nguyễn An']]).content
        self.assertEqual(roster(SimpleUploadedFile('students.xlsx', content)), [('a01', 'Nguyễn An')])
        for data in ('a,A\nA,A', 'a,=SUM(1)', 'b,$a\nx', ''):
            with self.assertRaises(ValidationError):
                roster(SimpleUploadedFile('x.csv', ('username,fullname\n' + data).encode()))

    def exam(self):
        self.problem.is_public = False
        self.problem.save()
        now = timezone.now()
        contest = Contest.objects.create(key='exam', name='Exam', is_visible=True, start_time=now - timedelta(hours=1),
                                         end_time=now + timedelta(hours=1), organization=self.org,
                                         is_organization_private=True)
        ContestProblem.objects.create(contest=contest, problem=self.problem, points=100, order=1)
        self.policy = ExamPolicy.objects.create(contest=contest, config_key='a' * 64, browser_keys='b' * 64)
        self.part = ContestParticipation.objects.create(contest=contest, user=self.student, virtual=0)
        self.student.current_contest = self.part
        self.student.save()

    def seb(self, path):
        def digest(char):
            return hashlib.sha256(('https://testserver' + path + char * 64).encode()).hexdigest()
        return dict(secure=True, HTTP_X_SAFEEXAMBROWSER_CONFIGKEYHASH=digest('a'),
                    HTTP_X_SAFEEXAMBROWSER_REQUESTHASH=digest('b'))

    def test_deny_direct_access(self):
        self.exam()
        for path in [self.submit_url, '/problem/sumab', '/problem/sumab/pdf', '/problem/sumab/raw',
                     '/contest/exam/all', '/problem/sumab/resubmit/1']:
            self.assertEqual(self.client.get(path, secure=True).status_code, 403, path)
        for path in [self.submit_url, '/problem/sumab']:
            self.assertEqual(self.client.post(path, {'source': 'abc'}).status_code, 403)
        self.assertFalse(Submission.objects.exists())

    def test_seb_keys(self):
        self.exam()
        path = self.submit_url
        self.assertEqual(self.client.get(path, **self.seb(path + '?x=1')).status_code, 403)
        self.assertEqual(self.client.get(path, **dict(self.seb(path), secure=False)).status_code, 403)
        response = self.client.get(path, **self.seb(path))
        self.assertNotContains(response, 'id="file_select"')
        self.assertNotContains(response, 'practice-run')
        self.assertTrue(ExamSession.objects.exists())
        self.assertIn('no-store', response['Cache-Control'])
        second = Client()
        second.force_login(self.student.user)
        self.assertEqual(second.get(path, **self.seb(path)).status_code, 403)

    def test_run_switch(self):
        self.exam()
        data = {'source': 'int main(){}', 'language': 'CPP17'}
        for allow in [False, True]:
            self.policy.allow_run = allow
            self.policy.save()
            response = self.client.post(self.run_url, data, content_type='application/json', **self.seb(self.run_url))
            self.assertEqual(response.status_code, 202 if allow else 403)
        self.assertEqual(self.client.get(response.json()['url']).status_code, 403)

    def test_expired(self):
        self.exam()
        Contest.objects.update(end_time=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get(self.submit_url, **self.seb(self.submit_url)).status_code, 403)

    def test_membership_revoked(self):
        self.exam()
        self.student.organizations.remove(self.org)
        self.assertEqual(self.client.get(self.submit_url, **self.seb(self.submit_url)).status_code, 403)

    def test_login_from_seb_start_url(self):
        self.exam()
        response = Client().get('/contest/exam', secure=True)
        self.assertEqual(response.status_code, 302)
        self.assertIn('next=/contest/exam', response.url)

    def test_settings(self):
        self.exam()
        url = reverse('exam_settings', args=['exam'])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.teacher.user.is_superuser = True
        self.teacher.user.save()
        self.client.force_login(self.teacher.user)
        response = self.client.get(url)
        self.assertNotContains(response, 'a' * 64)
        self.assertEqual(self.client.post(url, {'require_seb': 'on', 'config_key': 'bad'}).status_code, 400)
        self.assertEqual(self.client.post(url, {'require_seb': 'on', 'allow_run': 'on'}).status_code, 302)
        self.policy.refresh_from_db()
        self.assertTrue(self.policy.allow_run)
        self.assertEqual(self.policy.config_key, 'a' * 64)

    def test_source_protected_even_outside_contest(self):
        self.exam()
        sub = Submission.objects.create(user=self.student, problem=self.problem, language=self.lang,
                                        contest_object=self.part.contest)
        self.student.remove_contest()
        for url in [f'/src/{sub.pk}', f'/src/{sub.pk}/download', f'/submission/{sub.pk}', '/contest/exam/join']:
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_submit_both_paths(self):
        self.exam()
        payload = {'source': 'int main(){}', 'language': self.lang.pk}
        with patch.object(Submission, 'judge') as judge:
            for url in [self.submit_url, '/problem/sumab']:
                self.assertEqual(self.client.post(url, payload, **self.seb(url)).status_code, 302)
            self.assertEqual(judge.call_count, 2)
        self.assertEqual(Submission.objects.filter(contest_object=self.part.contest).count(), 2)

    def test_session_close(self):
        self.exam()
        path = self.submit_url
        self.assertEqual(self.client.get(path, **self.seb(path)).status_code, 200)
        ExamSession.objects.update(finished=timezone.now())
        self.assertEqual(self.client.get(path, **self.seb(path)).status_code, 403)

    def test_join_and_leave(self):
        self.exam()
        self.student.remove_contest()
        self.part.delete()
        join = '/contest/exam/join'
        leave = '/contest/exam/leave'
        self.assertEqual(self.client.post(join, **self.seb(join)).status_code, 302)
        session = ExamSession.objects.get()
        self.assertIsNone(session.finished)
        self.assertEqual(self.client.post(leave, **self.seb(leave)).status_code, 302)
        session.refresh_from_db()
        self.assertIsNotNone(session.finished)
        self.assertEqual(self.client.post(join, **self.seb(join)).status_code, 403)
        self.student.refresh_from_db()
        self.assertIsNone(self.student.current_contest_id)

    def test_no_public_or_shared_exam_task(self):
        self.exam()
        self.policy.full_clean()
        self.problem.is_public = True
        with self.assertRaises(ValidationError):
            self.problem.clean()
        self.problem.is_public = False
        now = timezone.now()
        contest = Contest.objects.create(key='other', name='Other', start_time=now, end_time=now + timedelta(hours=1))
        target = ContestProblem(contest=contest, problem=self.problem, points=100, order=1)
        with self.assertRaises(ValidationError):
            target.clean()
        target.save()
        with self.assertRaises(ValidationError):
            self.policy.full_clean()

    def test_expired_job(self):
        url = self.run_code().json()['url']
        CodeRun.objects.update(created=timezone.now() - timedelta(seconds=95))
        self.assertFalse(run_next())
        job = self.client.get(url).json()
        self.assertEqual(job['result']['status'], 'EXPIRED')
        self.assertEqual(CodeRun.objects.get().source, '')
        CodeRun.objects.update(created=timezone.now() - timedelta(minutes=11))
        self.assertFalse(run_next())
        self.assertFalse(CodeRun.objects.exists())

    def test_seb_no_other_source_or_external_task(self):
        self.exam()
        sub = Submission.objects.create(user=self.other, problem=self.problem, language=self.lang,
                                        contest_object=self.part.contest)
        for url in [f'/src/{sub.pk}', f'/submission/{sub.pk}', '/problem/outside', self.class_url,
                    reverse('language_template_ajax')]:
            self.assertEqual(self.client.get(url, **self.seb(url)).status_code, 403, url)
