"""Starter dive spots so Nearby isn't empty on day one.

    python manage.py seed_spots          # add well-known spots (safe to re-run, OK for production)
    python manage.py seed_spots --demo   # also give the demo users from `seed` home areas, spots and a buddy post

Coordinates are approximate (to roughly a kilometre); fix them in the admin if needed.
"""
import json
from datetime import date, timedelta

from django.core.management.base import BaseCommand

from api.models import BuddyPost, DiveSpot, User, UserSpot
from api.nearby import coarsen

SPOTS = [
    # name, kind, lat, lng, country
    ('Blue Hole, Dahab', 'sea', 28.572, 34.537, 'Egypt'),
    ('Lighthouse, Dahab', 'sea', 28.499, 34.518, 'Egypt'),
    ("Dean's Blue Hole", 'sea', 23.106, -75.004, 'Bahamas'),
    ('Kalamata', 'sea', 37.020, 22.110, 'Greece'),
    ('Villefranche-sur-Mer', 'sea', 43.704, 7.311, 'France'),
    ('Y-40 The Deep Joy', 'pool', 45.331, 11.787, 'Italy'),
    ('Nemo 33', 'pool', 50.807, 4.315, 'Belgium'),
    ('Deep Dive Dubai', 'pool', 25.193, 55.400, 'United Arab Emirates'),
    ('Panglao', 'sea', 9.550, 123.770, 'Philippines'),
    ('Amed', 'sea', -8.340, 115.660, 'Indonesia'),
    ('Los Cristianos, Tenerife', 'sea', 28.048, -16.718, 'Spain'),
    ('Sardina del Norte, Gran Canaria', 'sea', 28.150, -15.700, 'Spain'),
    ('Piscina Bernat Picornell, Barcelona', 'pool', 41.364, 2.153, 'Spain'),
    ('Sloterparkbad, Amsterdam', 'pool', 52.372, 4.818, 'Netherlands'),
    ('Nordnes Sjøbad, Bergen', 'sea', 60.400, 5.303, 'Norway'),
]

# Demo users from `seed`: (home area label, lat, lng, disciplines, comfort depth, home spot names)
DEMO = {
    'alice': ('Dahab', 28.50, 34.51, ['depth', 'static'], 40, ['Blue Hole, Dahab', 'Lighthouse, Dahab']),
    'ben': ('Barcelona', 41.39, 2.17, ['dynamic', 'static'], 15, ['Piscina Bernat Picornell, Barcelona']),
    'caro': ('Tenerife', 28.05, -16.71, ['static', 'depth'], 30, ['Los Cristianos, Tenerife']),
    'diego': ('Gran Canaria', 28.10, -15.42, ['depth'], 70, ['Sardina del Norte, Gran Canaria', 'Los Cristianos, Tenerife']),
    'eva': ('Amsterdam', 52.37, 4.90, ['static', 'dynamic'], 10, ['Sloterparkbad, Amsterdam', 'Nemo 33']),
    'finn': ('Bergen', 60.39, 5.32, ['depth', 'dynamic'], 35, ['Nordnes Sjøbad, Bergen']),
    'test': ('Tenerife', 28.10, -16.60, ['depth', 'static'], 20, ['Los Cristianos, Tenerife']),
}


class Command(BaseCommand):
    help = 'Add well-known freediving spots (and, with --demo, nearby data for the demo users).'

    def add_arguments(self, parser):
        parser.add_argument('--demo', action='store_true', help='Also set up the demo users from `seed`.')

    def handle(self, *args, **opts):
        created = 0
        by_name = {}
        for name, kind, lat, lng, country in SPOTS:
            spot, was_created = DiveSpot.objects.get_or_create(
                name=name, defaults={'kind': kind, 'lat': lat, 'lng': lng, 'country': country},
            )
            by_name[name] = spot
            created += was_created
        self.stdout.write(f'  {created} new spots ({len(SPOTS)} in the starter list)')

        if not opts['demo']:
            return
        for username, (area, lat, lng, disciplines, depth, spot_names) in DEMO.items():
            user = User.objects.filter(username=username).first()
            if not user:
                continue
            user.home_area = area
            user.home_lat, user.home_lng = coarsen(lat, lng)
            user.disciplines = json.dumps(disciplines)
            user.comfort_depth = depth
            user.save(update_fields=['home_area', 'home_lat', 'home_lng', 'disciplines', 'comfort_depth'])
            for n in spot_names:
                UserSpot.objects.get_or_create(user=user, spot=by_name[n])
        diego = User.objects.filter(username='diego').first()
        if diego:
            BuddyPost.objects.get_or_create(
                author=diego, spot=by_name['Los Cristianos, Tenerife'], dive_date=date.today() + timedelta(days=3),
                defaults={'discipline': 'depth', 'target_depth': 30,
                          'note': 'Morning CWT session off the buoy, line and lanyard provided. Looking for someone comfortable at 25m+.'},
            )
        self.stdout.write(self.style.SUCCESS('  Demo users have home areas, spots and a buddy post'))
