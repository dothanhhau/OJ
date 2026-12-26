"""Enforce exam admission and resource access on the server, including alternate views."""
import hashlib
import hmac
import re

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import salted_hmac

from judge.models import ExamPolicy, ExamSession, Submission


def valid_seb(request, policy):
    if not request.is_secure() or not request.session.session_key or request.headers.get('Authorization'):
        return False
    url = request.build_absolute_uri().split('#', 1)[0]

    def matches(header, key):
        value = request.headers.get(header, '')
        if not re.fullmatch('[a-f0-9]{64}', value) or not re.fullmatch('[a-f0-9]{64}', key):
            return False
        return hmac.compare_digest(value, hashlib.sha256((url + key).encode()).hexdigest())

    return matches('X-SafeExamBrowser-ConfigKeyHash', policy.config_key) and any(
        matches('X-SafeExamBrowser-RequestHash', key) for key in policy.browser_keys.split()
    )


def verify(request, policy, *, admission=False):
    contest = policy.contest
    user = request.user
    if not user.is_authenticated:
        raise PermissionDenied
    profile = request.profile
    if user.is_superuser or contest.is_editable_by(user):
        return
    if not policy.require_seb:
        if not request.exam_policy:
            request.exam_policy = policy
        return
    request.exam_policy = policy
    now = timezone.now()
    if (not valid_seb(request, policy) or not contest.is_visible or
            not contest.start_time <= now < contest.end_time or
            not (contest.is_private or contest.is_organization_private) or
            (contest.is_organization_private and
             not profile.organizations.filter(pk=contest.organization_id).exists()) or
            (contest.is_private and not contest.private_contestants.filter(pk=profile.pk).exists()) or
            contest.banned_users.filter(pk=profile.pk).exists()):
        raise PermissionDenied
    part = request.participation
    if admission and (not part or part.contest_id != contest.pk):
        if (request.resolver_match.url_name == 'contest_join' and ExamSession.objects.filter(
                participation__contest=contest, participation__user=profile, finished__isnull=False).exists()):
            raise PermissionDenied
        return  # ContestJoin performs registration and access-code checks.
    if (not part or part.contest_id != contest.pk or part.user_id != profile.pk or
            not part.live or part.is_disqualified or part.pre_registered or now >= part.end_time):
        raise PermissionDenied
    binding = salted_hmac('classroom.seb', request.session.session_key, algorithm='sha256').hexdigest()
    session, created = ExamSession.objects.get_or_create(participation=part, defaults={'binding': binding})
    if session.finished or not hmac.compare_digest(session.binding, binding):
        raise PermissionDenied
    if not created:
        ExamSession.objects.filter(pk=session.pk).update(verified=now)


def check_problem(request, problem, *, run=False, submit=False):
    policies = ExamPolicy.objects.filter(contest__contest_problems__problem=problem).select_related('contest')
    current = request.participation
    for policy in policies:
        if policy.require_seb or (current and current.contest_id == policy.contest_id):
            verify(request, policy)
            if run and not policy.allow_run:
                raise PermissionDenied
            if submit and request.FILES and not policy.allow_upload:
                raise PermissionDenied
    if current and not problem.contests.filter(contest_id=current.contest_id).exists() and (run or submit):
        if ExamPolicy.objects.filter(contest_id=current.contest_id, require_seb=True).exists():
            raise PermissionDenied


class ExamMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.exam_policy = None
        request.run_enabled = settings.CLASSROOM_RUN_ENABLED
        response = self.get_response(request)
        policy = request.exam_policy
        if policy or request.path.startswith('/classroom/'):
            add_never_cache_headers(response)
        if (policy and policy.require_seb and request.resolver_match.url_name == 'contest_join' and
                request.method == 'POST' and response.status_code == 302 and request.profile.current_contest_id):
            request.participation = request.profile.current_contest
            verify(request, policy)
        if (policy and policy.require_seb and request.resolver_match.url_name == 'contest_leave' and
                request.method == 'POST' and response.status_code == 302 and request.participation):
            ExamSession.objects.filter(participation=request.participation).update(finished=timezone.now())
        return response

    def process_view(self, request, view, args, kwargs):
        name = request.resolver_match.url_name
        if name in ('auth_login', 'auth_logout', 'login_2fa') or request.user.is_superuser:
            return
        part = request.participation
        policies = ExamPolicy.objects.select_related('contest')
        key = kwargs.get('contest') or kwargs.get('contest_code')
        if key:
            for policy in policies.filter(contest__key=key, require_seb=True):
                if not request.user.is_authenticated and name in ('contest_view', 'contest_join'):
                    return redirect_to_login(request.get_full_path())
                verify(request, policy, admission=name in ('contest_view', 'contest_join', 'contest_register'))
        if part:
            for policy in policies.filter(contest_id=part.contest_id):
                verify(request, policy)
                if policy.require_seb and key and key != policy.contest.key:
                    raise PermissionDenied
        active = request.exam_policy
        if active and active.require_seb and part and part.contest_id == active.contest_id:
            if kwargs.get('problem') and not active.contest.contest_problems.filter(
                    problem__code=kwargs['problem']).exists():
                raise PermissionDenied
            if name in ('problem_comments', 'contest_comments', 'language_template_ajax', 'classroom'):
                raise PermissionDenied
        if kwargs.get('problem'):
            for policy in policies.filter(contest__contest_problems__problem__code=kwargs['problem'], require_seb=True):
                verify(request, policy)
        ids = [kwargs.get('submission')]
        if name in ('submission_testcases_query', 'submission_single_query'):
            ids.append(request.GET.get('id'))
        if name == 'diff_submissions':
            ids.extend([request.GET.get('first_id'), request.GET.get('second_id')])
        for pk in filter(None, ids):
            try:
                number = int(pk)
            except ValueError:
                raise PermissionDenied
            if not 0 < number <= 2**63 - 1:
                raise PermissionDenied
            item = Submission.objects.select_related('problem').filter(pk=number).first()
            if item:
                if (active and active.require_seb and
                        (item.user_id != request.profile.pk or item.contest_object_id != active.contest_id)):
                    raise PermissionDenied
                check_problem(request, item.problem)
                if item.contest_object_id:
                    for policy in policies.filter(contest_id=item.contest_object_id, require_seb=True):
                        verify(request, policy)
        if request.exam_policy and request.exam_policy.require_seb and not request.user.is_staff:
            if name in ('problem_editorial', 'problem_editorial_comments', 'problem_download_full_package',
                        'problem_download_archived_data', 'submission_source_download', 'diff_submissions'):
                raise PermissionDenied
