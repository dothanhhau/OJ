import logging
import subprocess
import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections, transaction
from django.utils import timezone

from classroom_runner.container import run_container
from judge.models import CodeRun

logger = logging.getLogger(__name__)


def sandbox(job):
    return run_container(job, getattr(settings, 'CLASSROOM_RUNTIME', 'runsc'))


def run_next():
    now = timezone.now()
    CodeRun.objects.filter(created__lt=now - timedelta(minutes=10)).delete()
    CodeRun.objects.filter(state__in=['queued', 'running'], created__lt=now - timedelta(seconds=90)).update(
        state='failed', source='', stdin='', result={'status': 'EXPIRED'},
    )
    with transaction.atomic():
        job = CodeRun.objects.select_for_update(skip_locked=True).filter(state='queued').order_by('created').first()
        if not job:
            return False
        CodeRun.objects.filter(pk=job.pk).update(state='running', source='', stdin='')
    try:
        result = sandbox(job)
        state = 'done'
    except (ValueError, OSError, subprocess.SubprocessError):
        logger.error('Sandbox unavailable for job %s', job.pk)
        state, result = 'failed', {'status': 'UNAVAILABLE'}
    CodeRun.objects.filter(pk=job.pk, state='running').update(state=state, result=result)
    return True


class Command(BaseCommand):
    help = 'Run one classroom queue consumer on a dedicated worker with rootless Docker and gVisor.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            done = run_next()
            if options['once']:
                return
            if not done:
                time.sleep(0.75)
