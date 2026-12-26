import re
import uuid

from django.core.exceptions import ValidationError
from django.db import models
from fernet_fields import EncryptedTextField


class ExamPolicy(models.Model):
    contest = models.OneToOneField('Contest', on_delete=models.CASCADE, related_name='exam_policy')
    require_seb = models.BooleanField('Bắt buộc dùng SEB', default=True)
    allow_run = models.BooleanField('Cho chạy thử', default=False)
    allow_upload = models.BooleanField('Cho tải mã nguồn lên', default=False)
    config_key = EncryptedTextField(blank=True)
    browser_keys = EncryptedTextField(blank=True, help_text='Mỗi dòng một Browser Exam Key của bản SEB được duyệt.')

    def __str__(self):
        return self.contest.key

    def clean(self):
        if self.require_seb:
            keys = self.browser_keys.split()
            if not keys or any(not re.fullmatch('[0-9a-f]{64}', k) for k in [self.config_key, *keys]):
                raise ValidationError('Cần Config Key và Browser Exam Key dạng 64 ký tự hex viết thường.')
            if self.contest_id:
                if not (self.contest.is_private or self.contest.is_organization_private):
                    raise ValidationError('Hãy tạo kỳ thi riêng cho lớp hoặc danh sách thí sinh.')
                problems = self.contest.contest_problems
                elsewhere = problems.model.objects.exclude(contest_id=self.contest_id)
                if elsewhere.filter(problem_id__in=problems.values('problem_id')).exists():
                    raise ValidationError('Mỗi đề thi SEB phải thuộc duy nhất một kỳ thi.')
                if problems.filter(problem__is_public=True).exists():
                    raise ValidationError('Đề bảo vệ bằng SEB phải là bài riêng chưa công bố.')


class ExamSession(models.Model):
    participation = models.OneToOneField('ContestParticipation', on_delete=models.CASCADE)
    binding = models.CharField(max_length=64, editable=False)
    started = models.DateTimeField(auto_now_add=True)
    verified = models.DateTimeField(auto_now=True)
    finished = models.DateTimeField(null=True, blank=True)


class Homework(models.Model):
    organization = models.ForeignKey('Organization', on_delete=models.CASCADE)
    problem = models.ForeignKey('Problem', on_delete=models.CASCADE)
    assigned = models.DateTimeField(auto_now_add=True)
    due = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['organization', 'problem'], name='class_homework_once'),
        ]


class CodeRun(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('Profile', on_delete=models.CASCADE)
    problem = models.ForeignKey('Problem', on_delete=models.CASCADE)
    participation = models.ForeignKey('ContestParticipation', on_delete=models.CASCADE, null=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    state = models.CharField(max_length=12, default='queued', db_index=True)
    source = models.TextField()
    stdin = models.TextField(blank=True)
    result = models.JSONField(default=dict)

    class Meta:
        indexes = [models.Index(fields=['user', 'created'], name='run_owner_time')]
