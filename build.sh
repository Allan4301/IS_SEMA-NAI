#!/usr/bin/env bash
# Build step for Render (and similar hosts). Prepares a demo database with
# Nairobi's wards, sample reports and staff accounts.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python scripts/compile_translations.py
python manage.py migrate --no-input
python manage.py seed_data
python manage.py train_classifier
python manage.py create_demo_data --force
