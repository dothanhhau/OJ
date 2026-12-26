import csv
import io
import re
import secrets
from collections import Counter
from datetime import datetime
from zipfile import BadZipFile, ZipFile
from zoneinfo import ZoneInfo

from defusedxml.common import DefusedXmlException
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from judge.models import Homework, Language, Organization, Problem, Profile, Submission

LOCAL = ZoneInfo('Asia/Ho_Chi_Minh')


def roster(upload):
    if not upload or upload.size > 1048576:
        raise ValidationError('Chọn tệp CSV hoặc XLSX tối đa 1 MiB.')
    try:
        raw = io.BytesIO(upload.read())
        if upload.name.lower().endswith('.xlsx'):
            with ZipFile(raw) as archive:
                if sum(f.file_size for f in archive.infolist()) > 4194304:
                    raise ValidationError('Tệp Excel giải nén quá lớn.')
            book = load_workbook(raw, read_only=True, keep_links=False)
            try:
                rows = list(book.active.iter_rows(max_col=2, max_row=202, values_only=True))
            finally:
                book.close()
        elif upload.name.lower().endswith('.csv'):
            rows = list(csv.reader(io.StringIO(raw.getvalue().decode('utf-8-sig')), strict=True))
        else:
            raise ValidationError('Chỉ hỗ trợ CSV UTF-8 và XLSX.')
    except (BadZipFile, InvalidFileException, DefusedXmlException, KeyError, ValueError, csv.Error, OSError,
            SyntaxError, TypeError, RuntimeError, EOFError, IndexError, AttributeError):
        raise ValidationError('Không đọc được tệp lớp.')
    if not rows or list(rows[0]) != ['username', 'fullname']:
        raise ValidationError('Hai cột đầu phải là username, fullname.')
    result = {}
    for line, row in enumerate(rows[1:], 2):
        if not any(row):
            continue
        if len(row) != 2 or not all(isinstance(v, str) for v in row):
            raise ValidationError(f'Dòng {line} cần hai ô văn bản.')
        username, name = (v.strip() for v in row)
        if (not re.fullmatch(r'[a-zA-Z0-9_]{1,30}', username) or not 1 <= len(name) <= 100 or
                re.search(r'[\x00-\x1f]', name) or name[0] in '=+-@' or username.lower() in result):
            raise ValidationError(f'Tên đăng nhập, họ tên không hợp lệ hoặc bị trùng ở dòng {line}.')
        result[username.lower()] = username, name
    if not 1 <= len(result) <= 200 or len(rows) > 201:
        raise ValidationError('Mỗi lượt cần từ 1 đến 200 học sinh.')
    return list(result.values())


def workbook(filename, rows):
    book = Workbook()
    sheet = book.active
    sheet.freeze_panes = 'B2'
    for row in rows:
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            if cell.data_type == 'f':
                cell.data_type = 's'
    sheet.auto_filter.ref = sheet.dimensions
    sheet.column_dimensions['A'].width = 22
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="{filename}.xlsx"'
    book.save(response)
    return response


@transaction.atomic
def enroll(org, rows):
    org = Organization.objects.select_for_update().get(pk=org.pk)
    if org.slots is not None and org.members.count() + len(rows) > org.slots:
        raise ValidationError('Vượt số thành viên cho phép của lớp.')
    if User.objects.filter(username__in=[row[0] for row in rows]).exists():
        raise ValidationError('Có tài khoản đã tồn tại. Hãy dùng chức năng duyệt thành viên cho tài khoản cũ.')
    lang = Language.objects.filter(key='CPP17', is_disabled=False).first()
    if not lang:
        raise ValidationError('Cần bật C++17 trước khi tạo tài khoản.')
    output = [['username', 'fullname', 'password']]
    for username, fullname in rows:
        password = secrets.token_hex(8)
        user = User.objects.create_user(username=username, first_name=fullname, password=password)
        profile = Profile.objects.create(user=user, language=lang)
        profile.organizations.add(org)
        output.append([username, fullname, password])
    return workbook('accounts-' + org.slug, output)


def report(students, tasks):
    now = timezone.now()
    results, errors = {}, Counter()
    tasks_by_id = {task.problem_id: task for task in tasks}
    attempts = Submission.objects.filter(
        problem_id__in=tasks_by_id, user_id__in=[student.pk for student in students], contest_object__isnull=True,
    ).values_list('user_id', 'problem_id', 'date', 'result', 'status').order_by('date', 'id')
    for user, problem, date, result, status in attempts.iterator():
        task = tasks_by_id[problem]
        if date < task.assigned:
            continue
        code = result or status
        if code in ('CE', 'WA', 'TLE', 'MLE', 'RTE', 'OLE', 'IR', 'PAC'):
            errors[code] += 1
        key = user, problem
        if results.get(key) not in ('AC', 'AC trễ'):
            results[key] = 'AC trễ' if code == 'AC' and date > task.due else code
    rows = []
    for student in students:
        marks = [results.get((student.pk, task.problem_id), 'Quá hạn' if now > task.due else 'Chưa nộp')
                 for task in tasks]
        count = sum(m in ('AC', 'AC trễ') for m in marks)
        rows.append([student.user.username, *marks, f'{count}/{len(tasks)}'])
    return rows, errors.most_common()


@login_required
@require_http_methods(['GET', 'POST'])
def classroom(request, slug):
    org = get_object_or_404(Organization, slug=slug)
    teacher = request.user.is_superuser or org.is_admin(request.profile)
    if not teacher and request.profile not in org:
        raise PermissionDenied
    available = Problem.objects.filter(organization=org, is_public=True, is_organization_private=True,
                                       archived_at=None, deleted_at=None).exclude(
        contests__contest__exam_policy__require_seb=True,
    ).order_by('code')
    error = None
    if request.method == 'POST':
        if not teacher:
            raise PermissionDenied
        try:
            if 'roster' in request.POST:
                if not request.user.has_perm('auth.add_user'):
                    raise PermissionDenied
                return enroll(org, roster(request.FILES.get('students')))
            problem = get_object_or_404(available, code=request.POST.get('problem'))
            due = datetime.strptime(request.POST.get('due', ''), '%Y-%m-%dT%H:%M').replace(tzinfo=LOCAL)
            if due <= timezone.now():
                raise ValidationError('Hạn nộp phải ở tương lai.')
            Homework.objects.update_or_create(organization=org, problem=problem, defaults={'due': due})
            return redirect('classroom', slug=slug)
        except ValidationError as exc:
            error = exc.messages[0]
        except (ValueError, IntegrityError):
            error = 'Hạn nộp hoặc tài khoản không hợp lệ. Chưa lưu dữ liệu.'
    students = org.members.exclude(pk__in=org.admins.all()).select_related('user').order_by('user__username')
    if not teacher:
        students = students.filter(pk=request.profile.pk)
    tasks = list(Homework.objects.filter(organization=org, problem__in=available).select_related('problem')
                 .order_by('due', 'pk'))
    rows, errors = report(list(students), tasks)
    if request.GET.get('export') and teacher:
        return workbook('progress-' + org.slug, [['Học sinh', *[t.problem.code for t in tasks], 'Đã giải'], *rows])
    return render(request, 'organization/classroom.html', {
        'title': 'Bài tập · ' + org.name, 'organization': org, 'teacher': teacher, 'rows': rows,
        'errors': errors, 'tasks': [(t.problem, t.due.astimezone(LOCAL).strftime('%d/%m/%Y %H:%M')) for t in tasks],
        'available': available if teacher else [], 'error': error,
    }, status=400 if error else 200)
