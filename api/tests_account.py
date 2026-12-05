import json
import re

from django.core import mail
from django.test import TestCase

from .auth import create_reset_token, create_token
from .models import Comment, Dive, Message, Post, Report, User
from .tests_nearby import Api, make_user


def post_json(client, path, data, token=None):
    kw = {'data': json.dumps(data), 'content_type': 'application/json'}
    if token:
        kw['HTTP_AUTHORIZATION'] = f'Bearer {token}'
    return client.post(f'/api{path}', **kw)


class RegisterAgeTests(TestCase):
    def test_sign_up_requires_age_confirmation(self):
        data = {'username': 'kid', 'email': 'kid@example.com', 'password': 'secret1'}
        self.assertEqual(post_json(self.client, '/auth/register', data).status_code, 400)
        self.assertFalse(User.objects.filter(username='kid').exists())
        r = post_json(self.client, '/auth/register', {**data, 'age_confirmed': True})
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(User.objects.get(username='kid').age_confirmed_at)


class DeleteAccountTests(Api, TestCase):
    def test_needs_the_right_password(self):
        me = make_user('ana')
        r = self.call('delete', '/users/me', me, {'password': 'wrong'})
        self.assertEqual(r.status_code, 400)
        self.assertTrue(User.objects.filter(id=me.id).exists())

    def test_deletes_account_and_content_and_signs_out(self):
        me, other = make_user('ana'), make_user('ben')
        post = Post.objects.create(user=me, content='hi')
        Comment.objects.create(post=post, user=other, content='hey')
        Dive.objects.create(user=me, discipline='static', value=120, dive_date='2026-01-01')
        Message.objects.create(sender=other, receiver=me, content='yo')
        token = create_token(me.id)
        r = self.call('delete', '/users/me', me, {'password': 'pw123456'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(id=me.id).exists())
        self.assertFalse(Post.objects.filter(id=post.id).exists())
        self.assertFalse(Dive.objects.filter(user_id=me.id).exists())
        self.assertFalse(Message.objects.exists())
        self.assertTrue(User.objects.filter(id=other.id).exists())
        r = self.client.get('/api/users/me', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(r.status_code, 401)


class PasswordResetTests(TestCase):
    def test_forgot_sends_a_link_only_to_real_accounts_but_answers_the_same(self):
        make_user('ana')
        a = post_json(self.client, '/auth/forgot', {'email': 'ana@example.com'})
        b = post_json(self.client, '/auth/forgot', {'email': 'nobody@example.com'})
        self.assertEqual((a.status_code, a.json()), (b.status_code, b.json()))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['ana@example.com'])
        self.assertRegex(mail.outbox[0].body, r'http://testserver/\?reset=\S+')

    def test_reset_changes_password_signs_out_and_link_works_once(self):
        user = make_user('ana')
        old_token = create_token(user.id)
        post_json(self.client, '/auth/forgot', {'email': 'ana@example.com'})
        reset = re.search(r'\?reset=(\S+)', mail.outbox[0].body).group(1)

        r = post_json(self.client, '/auth/reset', {'token': reset, 'password': 'newpass1'})
        self.assertEqual(r.status_code, 200)
        # Old sessions are signed out
        r = self.client.get('/api/users/me', HTTP_AUTHORIZATION=f'Bearer {old_token}')
        self.assertEqual(r.status_code, 401)
        # The new password works, the old one doesn't
        self.assertEqual(post_json(self.client, '/auth/login', {'email': 'ana', 'password': 'pw123456'}).status_code, 401)
        r = post_json(self.client, '/auth/login', {'email': 'ana', 'password': 'newpass1'})
        self.assertEqual(r.status_code, 200)
        r = self.client.get('/api/users/me', HTTP_AUTHORIZATION=f'Bearer {r.json()["token"]}')
        self.assertEqual(r.status_code, 200)
        # The link can't be used again
        r = post_json(self.client, '/auth/reset', {'token': reset, 'password': 'another1'})
        self.assertEqual(r.status_code, 400)

    def test_rejects_forged_and_sign_in_tokens(self):
        user = make_user('ana')
        for token in ('nonsense', create_token(user.id), create_reset_token(user) + 'x'):
            with self.subTest(token=token[:12]):
                r = post_json(self.client, '/auth/reset', {'token': token, 'password': 'newpass1'})
                self.assertEqual(r.status_code, 400)

    def test_tokens_from_before_versioning_still_work(self):
        # Tokens issued before this change have no version; they count as version 0.
        from .auth import _encode
        import time
        user = make_user('ana')
        legacy = _encode({'u': user.id, 'e': int(time.time() * 1000) + 60_000})
        r = self.client.get('/api/users/me', HTTP_AUTHORIZATION=f'Bearer {legacy}')
        self.assertEqual(r.status_code, 200)


class ReportTests(Api, TestCase):
    def setUp(self):
        self.me, self.other = make_user('ana'), make_user('ben')

    def report(self, kind, id, reason='harassment', user=None):
        return self.call('post', '/reports', user or self.me, {'kind': kind, 'id': id, 'reason': reason, 'details': 'mean'})

    def test_report_post_keeps_a_copy_after_deletion(self):
        post = Post.objects.create(user=self.other, content='rude words')
        self.assertEqual(self.report('post', post.id).status_code, 200)
        self.other.delete()
        report = Report.objects.get()
        self.assertEqual((report.kind, report.reported_username, report.content, report.reporter_id),
                         ('post', 'ben', 'rude words', self.me.id))
        self.assertIsNone(report.reported_user_id)

    def test_report_user_and_comment(self):
        post = Post.objects.create(user=self.me, content='hi')
        comment = Comment.objects.create(post=post, user=self.other, content='spam link')
        self.assertEqual(self.report('user', self.other.id).status_code, 200)
        self.assertEqual(self.report('comment', comment.id, 'spam').status_code, 200)
        self.assertEqual(Report.objects.filter(reported_user=self.other).count(), 2)

    def test_only_messages_sent_to_you(self):
        to_me = Message.objects.create(sender=self.other, receiver=self.me, content='creepy')
        third = make_user('cy')
        not_mine = Message.objects.create(sender=self.other, receiver=third, content='private')
        self.assertEqual(self.report('message', to_me.id).status_code, 200)
        self.assertEqual(self.report('message', not_mine.id).status_code, 404)

    def test_rejects_bad_input_self_reports_and_duplicates(self):
        self.assertEqual(self.report('user', self.other.id, reason='because').status_code, 400)
        self.assertEqual(self.report('user', self.me.id).status_code, 400)
        self.assertEqual(self.report('user', 99999).status_code, 404)
        self.assertEqual(self.report('planet', 1).status_code, 404)
        self.report('user', self.other.id)
        self.report('user', self.other.id)
        self.assertEqual(Report.objects.count(), 1)

    def test_needs_sign_in(self):
        r = post_json(self.client, '/reports', {'kind': 'user', 'id': self.other.id, 'reason': 'spam'})
        self.assertEqual(r.status_code, 401)
