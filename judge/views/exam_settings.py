from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from judge.models import Contest, ExamPolicy, ExamSession


@sensitive_post_parameters('config_key', 'browser_keys')
@login_required
@require_http_methods(['POST', 'GET'])
@transaction.atomic
def settings_view(request, key):
    contest = get_object_or_404(Contest.objects.select_for_update(), key=key)
    if not contest.is_editable_by(request.user):
        raise PermissionDenied
    policy = ExamPolicy.objects.filter(contest=contest).first()
    sessions = ExamSession.objects.filter(participation__contest=contest).select_related('participation__user__user')
    error = ''
    if request.method == 'POST':
        if 'reset' in request.POST:
            target = get_object_or_404(sessions, pk=request.POST['reset'])
            target.delete()
            return redirect('exam_settings', key=key)
        policy = policy or ExamPolicy(contest=contest)
        policy.require_seb = 'require_seb' in request.POST
        policy.allow_run = 'allow_run' in request.POST
        policy.allow_upload = 'allow_upload' in request.POST
        policy.config_key = request.POST.get('config_key', '').strip().lower() or policy.config_key
        policy.browser_keys = request.POST.get('browser_keys', '').strip().lower() or policy.browser_keys
        try:
            policy.full_clean()
        except ValidationError as exc:
            error = exc.messages[0]
        else:
            policy.save()
            return redirect('exam_settings', key=key)
    return render(request, 'contest/classroom-settings.html', {
        'title': 'Thi trên SEB · ' + contest.name, 'contest': contest, 'policy': policy,
        'sessions': sessions, 'error': error,
    }, status=400 if error else 200)
