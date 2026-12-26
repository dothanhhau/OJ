import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_http_methods

from judge.exam import check_problem
from judge.models import CodeRun, Problem, Profile


def authorize(request, problem):
    check_problem(request, problem, run=True)
    if (not settings.CLASSROOM_RUN_ENABLED or not problem.is_accessible_by(request.user) or
            problem.is_deleted or problem.is_archived or problem.banned_users.filter(pk=request.profile.pk).exists() or
            not problem.allowed_languages.filter(key='CPP17', is_disabled=False).exists()):
        raise PermissionDenied


@login_required
@require_POST
def create(request, problem):
    task = get_object_or_404(Problem, code=problem)
    authorize(request, task)
    if request.content_type != 'application/json' or len(request.body) > 400000:
        return JsonResponse({'error': 'Yêu cầu không hợp lệ.'}, status=400)
    try:
        data = json.loads(request.body)
        source = data['source']
        stdin = data.get('stdin', '')
        if not isinstance(source, str) or not isinstance(stdin, str) or data.get('language') != 'CPP17':
            raise ValueError
        if not source.strip() or max(len(source.encode()), len(stdin.encode())) > 65536:
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError):
        return JsonResponse({'error': 'Chọn C++17 và nhập mã. Giới hạn mỗi ô 64 KiB.'}, status=400)
    with transaction.atomic():
        Profile.objects.select_for_update().get(pk=request.profile.pk)
        now = timezone.now()
        jobs = CodeRun.objects.filter(user=request.profile)
        if (jobs.filter(created__gt=now - timedelta(seconds=90), state__in=['queued', 'running']).exists() or
                jobs.filter(created__gt=now - timedelta(minutes=1)).count() >= 20):
            return JsonResponse({'error': 'Đang có lượt chạy hoặc đã đạt 20 lượt/phút.'}, status=429)
        job = CodeRun.objects.create(user=request.profile, problem=task, participation=request.participation,
                          source=source, stdin=stdin)
    return JsonResponse({'url': reverse('classroom_result', args=[job.pk]), 'state': 'queued'}, status=202)


@login_required
@require_http_methods(['GET', 'DELETE'])
def result(request, job_id):
    job = get_object_or_404(CodeRun.objects.select_related('problem'), pk=job_id, user=request.profile,
                            created__gte=timezone.now() - timedelta(minutes=10))
    if job.participation_id != request.profile.current_contest_id:
        raise PermissionDenied
    authorize(request, job.problem)
    if request.method == 'DELETE':
        if not CodeRun.objects.filter(pk=job.pk, state='queued').update(state='cancelled', source='', stdin=''):
            return JsonResponse({'error': 'Lượt chạy đã bắt đầu.'}, status=409)
        return JsonResponse({'state': 'cancelled'})
    return JsonResponse({'state': job.state, 'result': job.result})
