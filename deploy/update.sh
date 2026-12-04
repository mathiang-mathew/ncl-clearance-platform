#!/bin/bash
# Brings the live site up to date with the newest code on GitHub.
# Run it as yourself (not as ncl), from anywhere:
#   bash /srv/ncl/app/deploy/update.sh
#
# Everything sits inside main, so the whole script is read before
# "git pull" changes this file.

set -euo pipefail

main() {
    cd /srv/ncl/app

    echo "1. Backing up first, in case something goes wrong"
    sudo -u ncl deploy/backup.sh

    echo "2. Getting the new code"
    sudo -u ncl git pull --ff-only

    echo "3. Installing any new packages"
    sudo -u ncl /srv/ncl/venv/bin/pip install --quiet --disable-pip-version-check -r requirements.txt

    echo "4. Updating the database tables"
    sudo -u ncl /srv/ncl/venv/bin/python manage.py migrate

    echo "5. Copying the CSS, JavaScript and images for Nginx"
    sudo -u ncl /srv/ncl/venv/bin/python manage.py collectstatic --noinput

    echo "6. Restarting the app"
    sudo systemctl restart ncl
    sleep 3

    if systemctl is-active --quiet ncl; then
        echo "Done. The site runs the newest code."
    else
        echo "The app did not start. See why with: sudo journalctl -u ncl -n 50"
        exit 1
    fi
}

main
