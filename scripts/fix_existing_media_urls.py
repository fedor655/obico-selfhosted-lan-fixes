"""Rewrite already-stored absolute media URLs to relative ones.

Run inside the web container:
    sudo docker exec -i obico-server-web-1 python manage.py shell < fix_existing_media_urls.py

Safe to re-run. The HMAC digest is computed over the URL path only, so stripping
the scheme+host keeps existing signatures valid.
"""
from urllib.parse import urlparse
from app.models import Print

fixed = 0
for p in Print.objects.all():
    changed = False
    for field in ('video_url', 'tagged_video_url', 'poster_url'):
        value = getattr(p, field, None)
        if value and '://' in value:
            u = urlparse(value)
            setattr(p, field, u.path + (('?' + u.query) if u.query else ''))
            changed = True
    if changed:
        p.save(keep_deleted=True)
        fixed += 1
print('rewritten prints:', fixed)
