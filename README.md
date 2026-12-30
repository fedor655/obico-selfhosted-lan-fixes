# Self-hosted Obico on a LAN: surviving an IP change

> К сожалению, этого описания пока нет на русском. Его можно перевести самостоятельно, например встроенным переводчиком браузера.

> **Legacy.** This repository is no longer maintained and is kept for reference. For the current setup see
> [obico-spaghetti-pi](https://github.com/fedor655/obico-spaghetti-pi).

Fixes for a **self-hosted [Obico](https://www.obico.io/) server** running on a Raspberry Pi
on a home LAN, where the Pi gets its address from DHCP.

Obico stores its own address in several places. When the router hands the Pi a different IP,
things break in ways whose error messages point nowhere near the actual cause:

| Symptom | Real cause |
|---|---|
| `Server Error (500)` on `/accounts/login/` | `Site.DoesNotExist` — the new host is not in Django's Site table |
| Timelapse video: *"The media could not be loaded…"* | Stored media URL points at a stale host — or at `127.0.0.1`, which for the browser means the **viewer's own machine** |
| Agent log: `No route to host`, `ffmpeg failed! Exit code: 1` | Webcam stream URL taken from Moonraker had a hardcoded IP |
| Live stream never starts, agent reports `webcams: None` | `janus` package not installed |

Tested against Obico server `49c0bc70` (2026-07-11) with `moonraker-obico` 2.2.2 on a Pi 4 (Debian 12).

> **The real fix is a static IP.** Reserve the Pi's address in your router by MAC and none of
> this comes back. Everything below makes the setup tolerate the change anyway.

---

## 1. Media URLs → relative (the important one)

`patches/relative-media-urls.patch`

Obico builds browser-facing media URLs as `<protocol><domain>/media/...`, where `<domain>` is
`Syndicate.sites.first().domain`. That M2M ordering **is not deterministic** — it can return
any linked Site, including `127.0.0.1`. The browser then fetches the video from itself and
the HTML5 player reports the generic "media could not be loaded".

The patch drops the host entirely, so the browser resolves the URL against the page it is on:

```diff
-    external_url = new_signed_url(syndicate.build_full_url_for_syndicate(uri, syndicate_name))
+    external_url = new_signed_url(uri)
```

This is safe because the HMAC digest is computed over the **path only** — see
`lib/url_signing.py` — so existing signatures stay valid.

Apply:

```bash
cd ~/obico-server
cp backend/lib/fs_file_storage.py backend/lib/fs_file_storage.py.bak
patch -p1 < relative-media-urls.patch
sudo docker restart obico-server-web-1 obico-server-tasks-1
```

**Do not** change `build_full_url_for_syndicate()` itself — notification plugins
(Telegram, Discord, Twilio, Pushbullet) send those links to external services and need
them absolute.

**This patch is lost on `git pull`.** Re-apply after updating Obico.

## 2. Rewrite already-stored URLs

`scripts/fix_existing_media_urls.py` — the patch only affects *new* files; existing rows in
the DB still carry the old absolute URLs.

```bash
sudo docker exec -i obico-server-web-1 python manage.py shell < scripts/fix_existing_media_urls.py
```

## 3. Login 500 after an IP change

`scripts/register_site_after_ip_change.py`

There is no `SITE_ID` in this deployment, so Django resolves the Site by the request host.
Add the new host — **and attach it to the Syndicate**, otherwise anonymous requests
(the login page itself) still 500:

```python
site, _ = Site.objects.get_or_create(domain='192.168.0.115:3334', ...)
Syndicate.objects.first().sites.add(site)   # easy to miss, and it's required
```

⚠️ Do not add a bare `127.0.0.1` Site. With unpatched code it can win
`sites.first()` and poison every media URL generated afterwards. (Ask me how I know.)

## 4. Webcam stream URL for the agent

The `moonraker-obico` agent reads the stream URL from Moonraker, where it is stored with a
hardcoded IP. Pin it to localhost instead — the agent runs on the same host:

```ini
# ~/printer_data/config/moonraker-obico.cfg
[webcam]
snapshot_url = http://127.0.0.1:8080/?action=snapshot
stream_url = http://127.0.0.1:8080/?action=stream
disable_video_streaming = False
```

```bash
sudo systemctl restart moonraker-obico
```

## 5. janus

Without it, live streaming never starts and the agent reports `webcams: None`:

```bash
sudo apt-get install -y janus
sudo systemctl disable --now janus      # the agent spawns its own instance
sudo systemctl restart moonraker-obico
```

Verify the agent owns the janus process:

```bash
ps -o pid,ppid,args -C janus     # PPID should be the moonraker_obico process
```

---

## Operational notes

**Web container hangs periodically** (`unhealthy`, site unreachable). Restart it; give it
1–2 minutes to come back:

```bash
sudo docker restart obico-server-web-1
```

**Disk fills up.** The Docker build cache from building Obico on the Pi is typically several GB
and safe to drop:

```bash
sudo docker builder prune -af
```

**Live streaming still isn't reliable here.** On this hardware the janus WebSocket connects and
drops after a couple of seconds, while timelapses work fine. Running the Obico server, its ML
API, Klipper, a camera and ffmpeg on one Pi 4 is a lot. For live viewing, Mainsail reads the
camera directly with none of that machinery — or check the stream itself at
`http://<pi>:8080/?action=stream`.

## License

Patch and scripts: same license as Obico (AGPLv3).
