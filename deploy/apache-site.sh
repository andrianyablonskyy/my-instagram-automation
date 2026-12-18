#!/usr/bin/env bash
# Apache vhost + Let's Encrypt certificate for the app, in the same style as the
# server's other sites (webroot challenge in /var/www/letsencrypt, HTTP -> HTTPS
# redirect, reverse proxy to a localhost port). Safe to run on every deploy:
# it only reloads Apache when the config changed and `apache2ctl configtest` passes.
#
# Usage (as root): apache-site.sh <domain> <local port>
set -euo pipefail

DOMAIN=$1
PORT=$2
CONF=/etc/apache2/sites-available/$DOMAIN.conf
WEBROOT=/var/www/letsencrypt
CERT_DIR=/etc/letsencrypt/live/$DOMAIN

http_block() {
cat <<CONF
<VirtualHost *:80>
    ServerName $DOMAIN

    # Let's Encrypt (webroot)
    Alias /.well-known/acme-challenge/ $WEBROOT/.well-known/acme-challenge/
    <Directory $WEBROOT/.well-known/acme-challenge/>
        Options None
        AllowOverride None
        Require all granted
    </Directory>

    # Everything else goes to HTTPS
    RewriteEngine On
    RewriteCond %{REQUEST_URI} !^/\.well-known/acme-challenge/
    RewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [R=301,L]

    ErrorLog \${APACHE_LOG_DIR}/$DOMAIN-error.log
    CustomLog \${APACHE_LOG_DIR}/$DOMAIN-access.log combined
</VirtualHost>
CONF
}

https_block() {
cat <<CONF

<VirtualHost *:443>
    ServerName $DOMAIN

    SSLEngine on
    SSLCertificateFile    $CERT_DIR/fullchain.pem
    SSLCertificateKeyFile $CERT_DIR/privkey.pem
    SSLProtocol           -all +TLSv1.2 +TLSv1.3
    SSLHonorCipherOrder   off
    SSLSessionTickets     off

    Header always set Strict-Transport-Security "max-age=31536000"
    Header always set X-Content-Type-Options "nosniff"
    Header always set Referrer-Policy "strict-origin-when-cross-origin"

    # Proxy to the igauto container (docker compose in /opt/igauto)
    ProxyRequests     Off
    ProxyPreserveHost On
    ProxyTimeout      300
    RequestHeader set X-Forwarded-Proto "https"
    RequestHeader set X-Forwarded-Port  "443"
    ProxyPass        / http://127.0.0.1:$PORT/ timeout=300 keepalive=On
    ProxyPassReverse / http://127.0.0.1:$PORT/

    # Webhook payloads up to 32 MB
    LimitRequestBody 33554432

    ErrorLog \${APACHE_LOG_DIR}/$DOMAIN-error.log
    CustomLog \${APACHE_LOG_DIR}/$DOMAIN-access.log combined
</VirtualHost>
CONF
}

# Write $1 as the site config; keep the old one if Apache rejects it.
install_conf() {
    local new=$1 backup
    if [ -f "$CONF" ] && cmp -s "$new" "$CONF"; then
        echo "Apache config for $DOMAIN unchanged."
        return 0
    fi
    backup=$(mktemp)
    [ -f "$CONF" ] && cp "$CONF" "$backup"
    install -m 644 "$new" "$CONF"
    a2ensite -q "$DOMAIN" >/dev/null
    if ! apache2ctl configtest; then
        echo "configtest failed, restoring the previous config" >&2
        if [ -s "$backup" ]; then cp "$backup" "$CONF"; else a2dissite -q "$DOMAIN"; rm -f "$CONF"; fi
        exit 1
    fi
    systemctl reload apache2
    echo "Apache config for $DOMAIN installed and reloaded."
}

a2enmod -q proxy proxy_http ssl headers rewrite >/dev/null
mkdir -p "$WEBROOT/.well-known/acme-challenge"

# Make Apache pick up renewed certificates (certbot's timer renews them).
HOOK=/etc/letsencrypt/renewal-hooks/deploy/reload-apache.sh
if [ ! -e "$HOOK" ]; then
    install -d "$(dirname "$HOOK")"
    printf '#!/bin/sh\nsystemctl reload apache2\n' > "$HOOK"
    chmod 755 "$HOOK"
fi
tmp=$(mktemp)

if [ ! -f "$CERT_DIR/fullchain.pem" ]; then
    # First run: HTTP-only site so Let's Encrypt can reach the challenge, then get the cert.
    http_block > "$tmp"
    install_conf "$tmp"
    certbot certonly --webroot -w "$WEBROOT" -d "$DOMAIN" \
        --non-interactive --agree-tos --keep-until-expiring --register-unsafely-without-email
fi

{ http_block; https_block; } > "$tmp"
install_conf "$tmp"
rm -f "$tmp"
