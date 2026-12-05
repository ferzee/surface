"""Account deletion, password reset and reporting."""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .auth import check_password, create_reset_token, hash_password, keyed_hash, user_for_reset_token
from .models import Comment, Message, PasswordResetRequest, Post, Report, User
from .views import PUBLIC_DIR, body, require_auth

log = logging.getLogger(__name__)


# ── Delete account ───────────────────────────────────────────────────────────

def delete_account(request):
    """DELETE /api/users/me with {"password": "..."}. Deletes the account and everything linked to it."""
    user = User.objects.get(id=request.user_id)
    if not check_password(body(request).get('password') or '', user.password_hash):
        return JsonResponse({'error': 'That password is not correct'}, status=400)
    with transaction.atomic():
        # Every table points at users with on_delete=CASCADE (reports use SET_NULL
        # and keep a copy of the reported content), so this removes the profile,
        # dives, posts, comments, likes, messages, buddies, events and spots.
        user.delete()
    for f in (PUBLIC_DIR / 'avatars').glob(f'{request.user_id}.*'):
        f.unlink(missing_ok=True)
    return JsonResponse({'success': True})


# ── Password reset ───────────────────────────────────────────────────────────

RESET_EMAIL = """Hi {username},

Someone asked to reset the password for your Surface account. If it was you, open this link within an hour to choose a new password:

{link}

If you didn't ask for this, you can ignore this email. Your password won't change.

Surface"""


# At most this many reset emails per address, and requests per IP address, per hour.
RESET_LIMIT_PER_EMAIL = 3
RESET_LIMIT_PER_IP = 10
RESET_WINDOW = timedelta(hours=1)


def client_ip(request):
    header = getattr(settings, 'SURFACE_CLIENT_IP_HEADER', '')
    ip = request.META.get(header, '') if header else ''
    # X-Forwarded-For style headers can hold a list; the first entry is the client.
    return ip.split(',')[0].strip() or request.META.get('REMOTE_ADDR', '')


@csrf_exempt
def forgot_password(request):
    """POST {"email": "..."}. Always answers the same way, so it can't be used to find out who has an account.

    Rate-limited per IP address (answers 429) and per email address (quietly
    sends nothing more, so the answer still doesn't reveal anything).
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    email = (body(request).get('email') or '').strip().lower()
    now = timezone.now()
    PasswordResetRequest.objects.filter(created_at__lt=now - timedelta(days=1)).delete()
    recent = PasswordResetRequest.objects.filter(created_at__gte=now - RESET_WINDOW)
    ip_hash = keyed_hash('ip', client_ip(request))
    if recent.filter(ip_hash=ip_hash).count() >= RESET_LIMIT_PER_IP:
        return JsonResponse({'error': 'Too many reset requests. Please wait an hour and try again.'}, status=429)
    email_hash = keyed_hash('email', email)
    over_email_limit = recent.filter(email_hash=email_hash).count() >= RESET_LIMIT_PER_EMAIL
    PasswordResetRequest.objects.create(email_hash=email_hash, ip_hash=ip_hash)
    user = User.objects.filter(email=email).first() if email and not over_email_limit else None
    if user:
        link = request.build_absolute_uri('/?reset=' + create_reset_token(user))
        try:
            send_mail('Reset your Surface password', RESET_EMAIL.format(username=user.username, link=link),
                      settings.DEFAULT_FROM_EMAIL, [user.email])
        except Exception:
            log.exception('Could not send password reset email')
    return JsonResponse({'success': True})


def _get_user(uid):
    return User.objects.filter(id=uid).first()


@csrf_exempt
def reset_password(request):
    """POST {"token": "...", "password": "..."}. Sets the new password and signs out every device."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    data = body(request)
    user = user_for_reset_token(data.get('token') or '', _get_user)
    if not user:
        return JsonResponse({'error': 'This reset link has expired or was already used. Ask for a new one.'}, status=400)
    password = data.get('password') or ''
    if len(password) < 6:
        return JsonResponse({'error': 'Password must be at least 6 characters'}, status=400)
    User.objects.filter(id=user.id).update(password_hash=hash_password(password),
                                           token_version=F('token_version') + 1)
    return JsonResponse({'success': True})


# ── Reports ──────────────────────────────────────────────────────────────────

REASONS = {r for r, _ in Report.REASONS}
MAX_REPORTS_PER_DAY = 20


def _report_target(kind, object_id, uid):
    """Return (reported user, content snapshot) for something the reporter can see, or None."""
    if kind == 'user':
        u = User.objects.filter(id=object_id).first()
        return (u, u.bio) if u else None
    if kind == 'post':
        p = Post.objects.select_related('user').filter(id=object_id).first()
        return (p.user, p.content) if p else None
    if kind == 'comment':
        c = Comment.objects.select_related('user').filter(id=object_id).first()
        return (c.user, c.content) if c else None
    if kind == 'message':
        # Only messages sent to you can be reported.
        m = Message.objects.select_related('sender').filter(id=object_id, receiver_id=uid).first()
        return (m.sender, m.content) if m else None
    return None


@csrf_exempt
@require_auth
def reports(request):
    """POST {"kind": "user|post|comment|message", "id": 1, "reason": "...", "details": "..."}"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    uid = request.user_id
    data = body(request)
    kind = data.get('kind')
    reason = data.get('reason')
    try:
        object_id = int(data.get('id'))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Nothing to report'}, status=400)
    if reason not in REASONS:
        return JsonResponse({'error': 'Pick a reason'}, status=400)
    target = _report_target(kind, object_id, uid)
    if not target:
        return JsonResponse({'error': 'Not found'}, status=404)
    reported, content = target
    if reported.id == uid:
        return JsonResponse({'error': "You can't report yourself"}, status=400)

    # Reporting the same thing twice just keeps the first report.
    if Report.objects.filter(reporter_id=uid, kind=kind, object_id=object_id, status='open').exists():
        return JsonResponse({'success': True})
    if Report.objects.filter(reporter_id=uid, created_at__gte=timezone.now() - timedelta(days=1)).count() >= MAX_REPORTS_PER_DAY:
        return JsonResponse({'error': 'You have sent a lot of reports today. Please email us instead.'}, status=429)

    report = Report.objects.create(
        reporter_id=uid, reported_user=reported, reported_username=reported.username,
        kind=kind, object_id=object_id, content=(content or '')[:5000],
        reason=reason, details=(data.get('details') or '').strip()[:2000],
    )
    to = getattr(settings, 'SURFACE_REPORTS_EMAIL', '')
    if to:
        try:
            send_mail(f'New report: {report.get_kind_display().lower()} by {reported.username}',
                      f'Reason: {report.get_reason_display()}\n\n{report.details}\n\n'
                      f'Review it in the admin: {request.build_absolute_uri(f"/admin/api/report/{report.id}/change/")}',
                      settings.DEFAULT_FROM_EMAIL, [to])
        except Exception:
            log.exception('Could not send report email')
    return JsonResponse({'success': True})
