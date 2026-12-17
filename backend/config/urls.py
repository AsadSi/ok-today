from django.urls import path

from core.api import api
from core.invite_page import invite, privacy, recover

urlpatterns = [
    path("api/v1/", api.urls),
    path("invite/<str:token>", invite),
    path("recover/<str:token>", recover),
    path("privacy", privacy),
]
