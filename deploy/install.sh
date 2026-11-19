#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
host=maxxiefilms.rondeau-cameira.fr
site=/etc/nginx/sites-available/maxxie_films
enabled=/etc/nginx/sites-enabled/maxxie_films
if ! command -v /usr/bin/gunicorn >/dev/null; then
    apt-get install -y gunicorn
fi
getent passwd maxxie_web >/dev/null || useradd --system --shell /usr/sbin/nologin maxxie_web
install -d /opt/maxxie-films-web /var/www/maxxie-films-acme
install -m 644 app.py /opt/maxxie-films-web/app.py
install -m 644 favicon.ico /opt/maxxie-films-web/favicon.ico
install -m 644 space-background.webp /opt/maxxie-films-web/
install -m 644 sitemap.xml robots.txt /opt/maxxie-films-web/
install -m 644 deploy/sync-posters.sh /opt/maxxie-films-web/
install -m 644 deploy/maxxie-films-posters.{service,timer} /etc/systemd/system/
install -m 644 deploy/maxxie-films-web.service /etc/systemd/system/
runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -d maxxie_films < deploy/catalogue.sql
runuser -u maxxie_web -- psql -XAt -d maxxie_films -c 'SELECT count(*) FROM public.web_catalogue'
if [[ ! -s /etc/maxxie-films-web.env ]]; then
    (umask 077; printf "WEB_SESSION_KEY=%s\n" "$(openssl rand -hex 32)" > /etc/maxxie-films-web.env)
fi
systemctl daemon-reload
systemctl start maxxie-films-posters.service
systemctl enable --now maxxie-films-posters.timer
systemctl enable maxxie-films-web
systemctl restart maxxie-films-web
if [[ ! -s /etc/letsencrypt/live/$host/fullchain.pem ]]; then
    awk '/^server / && ++n == 2 {exit} {print}' deploy/nginx.conf > "$site"
    ln -sfn "$site" "$enabled"
    nginx -t
    systemctl reload nginx
    certbot certonly --webroot -w /var/www/maxxie-films-acme -d "$host" --non-interactive --agree-tos --register-unsafely-without-email
fi
install -m 644 deploy/nginx.conf "$site"
ln -sfn "$site" "$enabled"
nginx -t
systemctl reload nginx
systemctl is-active maxxie-films-web maxxie-films-bot
