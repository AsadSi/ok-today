from django.urls import path

from core.api import api
from core.invite_page import invite

urlpatterns = [
    path("api/v1/", api.urls),
    path("invite/<str:token>", invite),
]
