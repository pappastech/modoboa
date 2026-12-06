"""Bayes training API urls."""

from rest_framework import routers

from . import viewsets

router = routers.SimpleRouter()
router.register(r"bayes/runs", viewsets.BayesRunViewSet, basename="bayes-run")

urlpatterns = router.urls
