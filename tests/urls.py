from django.contrib import admin
from django.urls import path

from tests.testapp.models import Customer

# A second admin site: Kora must leave it completely stock.
other_site = admin.AdminSite(name="other_admin")
other_site.register(Customer)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("other-admin/", other_site.urls),
]
