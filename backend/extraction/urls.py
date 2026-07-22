from django.urls import path

from .views import ERPPushView, ExtractView

urlpatterns = [
    path("extract", ExtractView.as_view(), name="extract"),
    path("erp/push", ERPPushView.as_view(), name="erp-push"),
]
