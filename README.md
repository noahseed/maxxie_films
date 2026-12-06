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

## Affiches et tests

Le HTML n'inclut plus les images. Le navigateur demande un seul lot d'affiches
pour la page à l'approche du premier emplacement, puis affiche chaque image
lorsqu'elle entre dans la zone visible. Le lot requiert la même session et
la même vérification d'appartenance Telegram que la page et n'est pas mis
en cache. Si le lot échoue, le catalogue et ses liens restent utilisables.

Vérification locale (sans Telegram ni base active) :
```sh
python -m pip install 'psycopg[binary]>=3.2,<4'
python -m unittest discover -s tests -v
```

## Configuration du catalogue

Le service web ne charge pas le fichier d'environnement complet du bot.
L'installation crée son fichier dédié, lisible par root uniquement, avec le
jeton Telegram, l'identifiant du canal et la clé de session web. Elle
préserve une clé de session existante. Après rotation du jeton ou changement
de canal, synchroniser puis redémarrer uniquement le service web :

```sh
sudo python3 /opt/maxxie-films-web/configure-web-env.py
sudo systemctl restart maxxie-films-web
```
