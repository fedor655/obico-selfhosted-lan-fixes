"""Fix 'Server Error (500)' on /accounts/login/ after the server's IP changes.

Obico has no SITE_ID set, so django.contrib.sites resolves the Site by the request's
host. A host that is not in the Site table raises Site.DoesNotExist -> HTTP 500.
The Site must ALSO be attached to the Syndicate, otherwise anonymous requests
(i.e. the login page) still fail.

Edit NEW_HOST, then run inside the web container:
    sudo docker exec -i obico-server-web-1 python manage.py shell < register_site_after_ip_change.py
"""
from django.contrib.sites.models import Site
from app.models import Syndicate

NEW_HOST = '192.168.0.115:3334'   # <-- set to how you reach the server in the browser

site, created = Site.objects.get_or_create(domain=NEW_HOST, defaults={'name': 'Obico LAN'})
syndicate = Syndicate.objects.first()
syndicate.sites.add(site)         # required, or the login page still 500s
print('site', site.id, site.domain, 'created' if created else 'already existed')
