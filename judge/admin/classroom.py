from django.contrib import admin
from django.utils import timezone

from judge.models import ExamPolicy, ExamSession


@admin.register(ExamPolicy)
class ExamPolicyAdmin(admin.ModelAdmin):
    list_display = ('contest', 'require_seb', 'allow_run', 'allow_upload')
    raw_id_fields = ('contest',)
    search_fields = ('contest__key',)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_add_permission = has_change_permission = has_delete_permission = has_view_permission


@admin.register(ExamSession)
class ExamSessionAdmin(admin.ModelAdmin):
    list_display = ('participation', 'started', 'verified', 'finished')
    readonly_fields = ('participation', 'started', 'verified', 'finished')
    actions = ['end_sessions']

    def has_add_permission(self, request):
        return False

    @admin.action(description='Kết thúc phiên thi đã chọn', permissions=['change'])
    def end_sessions(self, request, queryset):
        queryset.update(finished=timezone.now())
