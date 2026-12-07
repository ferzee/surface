from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from api import views as api_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('api.urls')),
    # Sign-in and sign-up moved into popups on the homepage; keep old links working.
    path('login.html', RedirectView.as_view(url='/?login')),
    path('register.html', RedirectView.as_view(url='/?signup')),
    path('', api_views.serve_public, {'filepath': 'index.html'}),
    path('<path:filepath>', api_views.serve_public),
]
