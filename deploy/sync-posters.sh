#!/bin/bash
set -euo pipefail
shopt -s nullglob
for image in /var/lib/maxxie-films-bot/posters/*.jpg; do
    name=${image##*/}
    [[ $name =~ ^[0-9]+-[a-f0-9]{16}\.jpg$ && ! -L $image && -f $image ]] || continue
    target=/var/cache/maxxie-films-web/$name
    if [[ ! -f $target || $image -nt $target ]]; then
        install -p -o root -g maxxie_web -m 640 "$image" "$target.new"
        mv -f "$target.new" "$target"
    fi
done
