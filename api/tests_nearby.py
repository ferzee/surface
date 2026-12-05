import json
from datetime import date, timedelta

from django.test import TestCase

from .auth import create_token, hash_password
from .models import (Block, BuddyPost, BuddyPostReply, BuddyRequest, DiveSpot,
                     Message, Notification, User, UserSpot)
from .nearby import bounding_box_q, coarsen, distance_band, haversine_km


def make_user(name, lat=None, lng=None, **kw):
    if lat is not None:
        lat, lng = coarsen(lat, lng)
    return User.objects.create(
        username=name, email=f'{name}@example.com', password_hash=hash_password('pw123456'),
        home_lat=lat, home_lng=lng, **kw,
    )


class Api:
    def call(self, method, path, user, data=None):
        kwargs = {'HTTP_AUTHORIZATION': f'Bearer {create_token(user.id)}'}
        if data is not None:
            kwargs['data'] = json.dumps(data)
            kwargs['content_type'] = 'application/json'
        return getattr(self.client, method)(f'/api{path}', **kwargs)


class HelperTests(TestCase):
    def test_coarsen_rounds_to_about_11km(self):
        self.assertEqual(coarsen(41.38879, 2.15899), (41.4, 2.2))

    def test_haversine_known_distance(self):
        # Barcelona to Madrid is about 505 km
        self.assertAlmostEqual(haversine_km(41.3874, 2.1686, 40.4168, -3.7038), 505, delta=5)

    def test_bands(self):
        self.assertEqual(distance_band(3), 'same area')
        self.assertEqual(distance_band(24.9), 'under 25 km')
        self.assertEqual(distance_band(99), 'under 100 km')
        self.assertEqual(distance_band(400), 'far away')
        self.assertIsNone(distance_band(None))

    def test_bounding_box_handles_antimeridian(self):
        fiji = DiveSpot.objects.create(name='East', lat=-17.0, lng=179.9)
        west = DiveSpot.objects.create(name='West', lat=-17.0, lng=-179.9)
        DiveSpot.objects.create(name='Far', lat=-17.0, lng=170.0)
        names = set(DiveSpot.objects.filter(bounding_box_q(-17.0, 179.95, 50, 'lat', 'lng')).values_list('name', flat=True))
        self.assertEqual(names, {fiji.name, west.name})


class NearbyMeTests(Api, TestCase):
    def setUp(self):
        self.u = make_user('ana')

    def test_home_location_is_stored_rounded(self):
        r = self.call('put', '/nearby/me', self.u, {'home_lat': 41.38879, 'home_lng': 2.15899, 'home_area': 'Barcelona'})
        self.assertEqual(r.status_code, 200)
        self.u.refresh_from_db()
        self.assertEqual((self.u.home_lat, self.u.home_lng), (41.4, 2.2))

    def test_validates_input(self):
        self.assertEqual(self.call('put', '/nearby/me', self.u, {'home_lat': 95, 'home_lng': 0}).status_code, 400)
        self.assertEqual(self.call('put', '/nearby/me', self.u, {'comfort_depth': 900}).status_code, 400)
        r = self.call('put', '/nearby/me', self.u, {'disciplines': ['depth', 'bogus']})
        self.assertEqual(r.json()['disciplines'], ['depth'])

    def test_clear_home_location(self):
        self.call('put', '/nearby/me', self.u, {'home_lat': 41.4, 'home_lng': 2.2})
        self.call('put', '/nearby/me', self.u, {'home_lat': None, 'home_lng': None})
        self.u.refresh_from_db()
        self.assertIsNone(self.u.home_lat)


class SpotTests(Api, TestCase):
    def setUp(self):
        self.u = make_user('ana', 41.39, 2.17)

    def test_create_and_dedupe(self):
        r = self.call('post', '/spots', self.u, {'name': 'Cala Mia', 'kind': 'sea', 'lat': 41.5, 'lng': 2.4})
        self.assertEqual(r.status_code, 201)
        r2 = self.call('post', '/spots', self.u, {'name': 'cala mia', 'kind': 'sea', 'lat': 41.503, 'lng': 2.401})
        self.assertTrue(r2.json()['existing'])
        self.assertEqual(DiveSpot.objects.count(), 1)

    def test_home_spot_cap(self):
        for i in range(6):
            s = DiveSpot.objects.create(name=f'S{i}', lat=41, lng=2)
            r = self.call('post', f'/spots/{s.id}/home', self.u)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(UserSpot.objects.filter(user=self.u).count(), 5)

    def test_list_nearby_spots_by_distance(self):
        DiveSpot.objects.create(name='Far', lat=48.85, lng=2.35)
        DiveSpot.objects.create(name='Near', lat=41.40, lng=2.18)
        names = [s['name'] for s in self.call('get', '/spots', self.u).json()]
        self.assertEqual(names, ['Near'])


class NearbyDiversTests(Api, TestCase):
    def setUp(self):
        self.me = make_user('me', 41.39, 2.17)          # Barcelona
        self.spot = DiveSpot.objects.create(name='Cala', lat=41.6, lng=2.6)
        UserSpot.objects.create(user=self.me, spot=self.spot)
        self.close = make_user('close', 41.40, 2.15, disciplines='["static"]', comfort_depth=10)
        self.mid = make_user('mid', 41.80, 2.20, disciplines='["depth"]', comfort_depth=40,
                             certifications='["AIDA 3"]')  # ~45 km
        self.far_sharer = make_user('farsharer', 52.37, 4.90)  # Amsterdam, shares a spot
        UserSpot.objects.create(user=self.far_sharer, spot=self.spot)
        self.far = make_user('far', 52.37, 4.90)
        self.hidden = make_user('hidden', 41.39, 2.17, discoverable=False)
        self.no_area = make_user('noarea')

    def names(self, qs=''):
        r = self.call('get', f'/nearby{qs}', self.me)
        self.assertEqual(r.status_code, 200)
        return [d['username'] for d in r.json()['divers']]

    def test_ranks_shared_spots_first_then_distance(self):
        self.assertEqual(self.names(), ['farsharer', 'close', 'mid'])

    def test_never_returns_coordinates_or_email(self):
        body = self.call('get', '/nearby', self.me).content.decode()
        for leaked in ('home_lat', 'home_lng', '41.4', 'email'):
            self.assertNotIn(leaked, body)
        divers = {d['username']: d for d in self.call('get', '/nearby', self.me).json()['divers']}
        self.assertEqual(divers['close']['distance_band'], 'same area')
        self.assertEqual(divers['mid']['distance_band'], 'under 50 km')
        self.assertEqual(divers['farsharer']['shared_spots'], ['Cala'])

    def test_filters(self):
        self.assertEqual(self.names('?discipline=depth'), ['mid'])
        self.assertEqual(self.names('?min_depth=20'), ['mid'])
        self.assertEqual(self.names('?cert=AIDA%203'), ['mid'])
        self.assertEqual(self.names('?radius=25'), ['farsharer', 'close'])

    def test_blocks_hide_both_directions(self):
        Block.objects.create(blocker=self.me, blocked=self.close)
        Block.objects.create(blocker=self.mid, blocked=self.me)
        self.assertEqual(self.names(), ['farsharer'])

    def test_needs_setup_without_area_or_spots(self):
        r = self.call('get', '/nearby', self.no_area).json()
        self.assertTrue(r['needs_setup'])

    def test_spot_only_user_still_matches(self):
        lonely = make_user('lonely')
        UserSpot.objects.create(user=lonely, spot=self.spot)
        r = self.call('get', '/nearby', lonely).json()
        self.assertEqual([d['username'] for d in r['divers']], ['farsharer', 'me'])
        self.assertIsNone(r['divers'][0]['distance_band'])


class BuddyPostTests(Api, TestCase):
    def setUp(self):
        self.author = make_user('author', 28.05, -16.71)
        self.local = make_user('local', 28.10, -16.60)
        self.faraway = make_user('faraway', 52.37, 4.90)
        self.spot = DiveSpot.objects.create(name='Los Cristianos', lat=28.048, lng=-16.718)
        self.soon = (date.today() + timedelta(days=2)).isoformat()

    def create(self, **kw):
        data = {'spot_id': self.spot.id, 'dive_date': self.soon, 'discipline': 'depth', 'target_depth': 25, **kw}
        return self.call('post', '/buddy-posts', self.author, data)

    def test_create_and_visibility(self):
        self.assertEqual(self.create().status_code, 201)
        self.assertEqual(len(self.call('get', '/buddy-posts', self.local).json()['posts']), 1)
        self.assertEqual(len(self.call('get', '/buddy-posts', self.faraway).json()['posts']), 0)
        UserSpot.objects.create(user=self.faraway, spot=self.spot)  # home spot overrides distance
        self.assertEqual(len(self.call('get', '/buddy-posts', self.faraway).json()['posts']), 1)

    def test_validation(self):
        self.assertEqual(self.create(dive_date=(date.today() - timedelta(days=1)).isoformat()).status_code, 400)
        self.assertEqual(self.create(dive_date=(date.today() + timedelta(days=90)).isoformat()).status_code, 400)
        self.assertEqual(self.create(discipline='spearfishing').status_code, 400)
        self.assertEqual(self.create(spot_id=9999).status_code, 400)

    def test_open_post_cap(self):
        for _ in range(5):
            self.assertEqual(self.create().status_code, 201)
        self.assertEqual(self.create().status_code, 400)

    def test_reply_notifies_and_sends_buddy_request(self):
        post_id = self.create().json()['id']
        r = self.call('post', f'/buddy-posts/{post_id}/reply', self.local)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['buddy_request_sent'])
        self.assertTrue(BuddyRequest.objects.filter(sender=self.local, receiver=self.author, status='pending').exists())
        self.assertTrue(Notification.objects.filter(recipient=self.author, type='buddy_post_reply').exists())
        self.assertEqual(self.call('post', f'/buddy-posts/{post_id}/reply', self.local).status_code, 400)
        mine = self.call('get', '/buddy-posts', self.author).json()['posts'][0]
        self.assertEqual([u['username'] for u in mine['replies']], ['local'])
        inbox = self.call('get', '/inbox', self.author).json()['notifications']
        self.assertEqual(inbox[-1]['type'], 'buddy_post_reply')
        self.assertEqual(inbox[-1]['buddy_post_spot'], 'Los Cristianos')

    def test_reply_between_buddies_sends_no_new_request(self):
        BuddyRequest.objects.create(sender=self.author, receiver=self.local, status='accepted')
        post_id = self.create().json()['id']
        r = self.call('post', f'/buddy-posts/{post_id}/reply', self.local)
        self.assertFalse(r.json()['buddy_request_sent'])

    def test_cannot_reply_to_own_closed_or_blocked(self):
        post_id = self.create().json()['id']
        self.assertEqual(self.call('post', f'/buddy-posts/{post_id}/reply', self.author).status_code, 400)
        Block.objects.create(blocker=self.author, blocked=self.local)
        self.assertEqual(self.call('post', f'/buddy-posts/{post_id}/reply', self.local).status_code, 400)
        self.assertEqual(len(self.call('get', '/buddy-posts', self.local).json()['posts']), 0)
        self.assertEqual(self.call('delete', f'/buddy-posts/{post_id}', self.local).status_code, 404)
        self.assertEqual(self.call('delete', f'/buddy-posts/{post_id}', self.author).status_code, 200)
        self.assertEqual(self.call('post', f'/buddy-posts/{post_id}/reply', self.faraway).status_code, 404)


class BlockTests(Api, TestCase):
    def setUp(self):
        self.a = make_user('a')
        self.b = make_user('b')

    def test_block_removes_connection_and_stops_contact(self):
        BuddyRequest.objects.create(sender=self.a, receiver=self.b, status='accepted')
        self.assertEqual(self.call('post', f'/blocks/{self.b.id}', self.a).status_code, 200)
        self.assertFalse(BuddyRequest.objects.exists())
        self.assertEqual(self.call('post', f'/buddies/request/{self.a.id}', self.b).status_code, 400)
        self.assertEqual(self.call('post', f'/messages/{self.a.id}', self.b, {'content': 'hi'}).status_code, 403)
        self.assertFalse(Message.objects.exists())
        self.assertEqual(self.call('get', f'/users/{self.a.id}', self.b).status_code, 404)
        self.assertTrue(self.call('get', f'/users/{self.b.id}', self.a).json()['blocked_by_me'])
        self.assertEqual(self.call('get', '/users/search?q=a', self.b).json(), [])
        self.assertEqual([u['username'] for u in self.call('get', '/blocks', self.a).json()], ['b'])
        self.call('delete', f'/blocks/{self.b.id}', self.a)
        self.assertEqual(self.call('get', f'/users/{self.a.id}', self.b).status_code, 200)

    def test_cannot_block_self(self):
        self.assertEqual(self.call('post', f'/blocks/{self.a.id}', self.a).status_code, 400)


class ProfilePrivacyTests(Api, TestCase):
    def test_email_hidden_on_other_profiles(self):
        a, b = make_user('a'), make_user('b')
        self.assertNotIn('email', self.call('get', f'/users/{a.id}', b).json())
        self.assertEqual(self.call('get', f'/users/{a.id}', a).json()['email'], 'a@example.com')


class NearbyPagingTests(Api, TestCase):
    def test_pages_through_all_divers(self):
        me = make_user('me', 41.39, 2.17)
        for i in range(57):
            make_user(f'diver{i:02d}', 41.39, 2.17)
        first = self.call('get', '/nearby?radius=25', me).json()
        self.assertEqual((first['total'], len(first['divers']), first['has_more']), (57, 50, True))
        second = self.call('get', '/nearby?radius=25&offset=50', me).json()
        self.assertEqual((len(second['divers']), second['has_more']), (7, False))
        names = [d['username'] for d in first['divers'] + second['divers']]
        self.assertEqual(len(set(names)), 57)
