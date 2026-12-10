from django.urls import include, path
def boom(request):
    raise RuntimeError("erreur volontaire du contre-audit")
urlpatterns = [path("boom/", boom), path("", include("config.urls"))]
