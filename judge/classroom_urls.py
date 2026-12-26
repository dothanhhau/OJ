from django.urls import path

from judge.views import classroom, code_run, exam_settings

urlpatterns = [
    path('exams/<str:key>/', exam_settings.settings_view, name='exam_settings'),
    path('groups/<slug:slug>/', classroom.classroom, name='classroom'),
    path('problems/<str:problem>/run/', code_run.create, name='classroom_run'),
    path('runs/<uuid:job_id>/', code_run.result, name='classroom_result'),
]
