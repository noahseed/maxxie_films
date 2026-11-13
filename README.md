# Maxxie Films

Catalogue privé sur https://maxxiefilms.rondeau-cameira.fr. Python et psycopg
lisent une vue dédiée dans la base PostgreSQL locale du bot. Le service
écoute uniquement en local, derrière Nginx.

Le site utilise le widget Telegram de @maxxie_films_bot. Dans @BotFather,
utiliser /setdomain pour associer maxxiefilms.rondeau-cameira.fr au bot.
Le serveur vérifie la signature Telegram puis l'appartenance au canal.

Sur le VPS Debian, exécuter `sudo bash deploy/install.sh`.
Prérequis : Nginx, Certbot, PostgreSQL, python3-psycopg, le DNS et la
configuration existante du bot dans /etc/maxxie-films-bot.env.
