"""Backup status API urls."""

from rest_framework import routers

from . import viewsets

router = routers.SimpleRouter()
router.register(r"backups/runs", viewsets.BackupRunViewSet, basename="backup-run")

urlpatterns = router.urls
