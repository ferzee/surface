"""Nearby buddy discovery: dive area, spots, divers near you, buddy posts, blocks.
Design: "Surface: nearby dive buddy discovery (v1 design)" doc."""
import json
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .emails import send_notification_email
from .models import (Block, BuddyPost, BuddyPostReply, BuddyRequest, DiveSpot,
                     Notification, User, UserSpot)
from .nearby import (DEFAULT_RADIUS_KM, DISCIPLINES, MAX_HOME_SPOTS,
                     MAX_RADIUS_KM, blocked_ids, bounding_box_q, coarsen,
                     distance_band, haversine_km, is_blocked_between,
                     parse_lat_lng)
from .views import CERT_OPTIONS, body, require_auth

SPOT_DEDUPE_KM = 1.0
MAX_OPEN_POSTS = 5          # guess: per author, to keep the list from being spammed
MAX_POST_DAYS_AHEAD = 60
SAFETY_TIP = 'Meet at a known spot or with a club, agree on your dive plan first, and never dive alone.'


def _json_list(raw):
    try:
        val = json.loads(raw) if raw else []
        return val if isinstance(val, list) else []
    except (ValueError, TypeError):
        return []


def _radius(request):
    try:
        r = int(request.GET.get('radius') or DEFAULT_RADIUS_KM)
    except ValueError:
        r = DEFAULT_RADIUS_KM
    return max(5, min(r, MAX_RADIUS_KM))


def _mini_user(u):
    return {'id': u.id, 'username': u.username, 'avatar': u.avatar, 'avatar_color': u.avatar_color}


def spot_dict(spot, home_ids=(), diver_count=None):
    d = {
        'id': spot.id, 'name': spot.name, 'kind': spot.kind,
        'lat': spot.lat, 'lng': spot.lng, 'country': spot.country,
        'is_home': spot.id in home_ids,
    }
    if diver_count is not None:
        d['diver_count'] = diver_count
    return d


def _buddy_status(uid, other_ids):
    """Map other user id -> 'buddies' | 'pending_sent' | 'pending_received'."""
    out = {}
    for br in BuddyRequest.objects.filter(
        Q(sender_id=uid, receiver_id__in=other_ids) | Q(receiver_id=uid, sender_id__in=other_ids)
    ):
        other = br.receiver_id if br.sender_id == uid else br.sender_id
        if br.status == 'accepted':
            out[other] = 'buddies'
        elif br.status == 'pending':
            out[other] = 'pending_sent' if br.sender_id == uid else 'pending_received'
    return out


# ── My dive area ─────────────────────────────────────────────────────────────

def _me_dict(user):
    home_ids = set(UserSpot.objects.filter(user=user).values_list('spot_id', flat=True))
    spots = DiveSpot.objects.filter(id__in=home_ids).order_by('name')
    return {
        'home_area': user.home_area,
        # Only ever returned to the user themselves, already rounded.
        'home_lat': user.home_lat,
        'home_lng': user.home_lng,
        'disciplines': _json_list(user.disciplines),
        'comfort_depth': user.comfort_depth,
        'discoverable': user.discoverable,
        'spots': [spot_dict(s, home_ids) for s in spots],
        'max_spots': MAX_HOME_SPOTS,
    }


@csrf_exempt
@require_auth
def nearby_me(request):
    user = User.objects.get(id=request.user_id)
    if request.method == 'GET':
        return JsonResponse(_me_dict(user))
    if request.method != 'PUT':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    data = body(request)
    fields = []
    if 'home_area' in data:
        user.home_area = (data.get('home_area') or '').strip()[:100]
        fields.append('home_area')
    if 'home_lat' in data or 'home_lng' in data:
        if data.get('home_lat') is None and data.get('home_lng') is None:
            user.home_lat = user.home_lng = None
        else:
            ll = parse_lat_lng(data.get('home_lat'), data.get('home_lng'))
            if not ll:
                return JsonResponse({'error': 'Invalid location'}, status=400)
            user.home_lat, user.home_lng = coarsen(*ll)
        fields += ['home_lat', 'home_lng']
    if 'disciplines' in data:
        ds = data.get('disciplines')
        if not isinstance(ds, list):
            return JsonResponse({'error': 'disciplines must be a list'}, status=400)
        user.disciplines = json.dumps([d for d in DISCIPLINES if d in ds])
        fields.append('disciplines')
    if 'comfort_depth' in data:
        cd = data.get('comfort_depth')
        if cd in (None, ''):
            user.comfort_depth = None
        else:
            try:
                cd = int(cd)
            except (TypeError, ValueError):
                return JsonResponse({'error': 'Invalid depth'}, status=400)
            if not 0 <= cd <= 300:
                return JsonResponse({'error': 'Depth must be between 0 and 300 m'}, status=400)
            user.comfort_depth = cd
        fields.append('comfort_depth')
    if 'discoverable' in data:
        user.discoverable = bool(data.get('discoverable'))
        fields.append('discoverable')
    if fields:
        user.save(update_fields=fields)
    return JsonResponse(_me_dict(user))


# ── Spots ────────────────────────────────────────────────────────────────────

@csrf_exempt
@require_auth
def spots(request):
    uid = request.user_id
    home_ids = set(UserSpot.objects.filter(user_id=uid).values_list('spot_id', flat=True))

    if request.method == 'GET':
        q = (request.GET.get('q') or '').strip()
        qs = DiveSpot.objects.annotate(n=Count('divers'))
        if q:
            results = list(qs.filter(name__icontains=q).order_by('-n', 'name')[:20])
        else:
            # Spots around a map centre (spots are public places), else around my home area.
            center = parse_lat_lng(request.GET.get('lat'), request.GET.get('lng'))
            if not center:
                me = User.objects.get(id=uid)
                if me.home_lat is None:
                    return JsonResponse([spot_dict(s, home_ids, s.n) for s in qs.filter(id__in=home_ids)], safe=False)
                center = (me.home_lat, me.home_lng)
            radius = _radius(request)
            cands = qs.filter(bounding_box_q(center[0], center[1], radius, 'lat', 'lng'))
            scored = [(haversine_km(center[0], center[1], s.lat, s.lng), s) for s in cands]
            results = [s for d, s in sorted(scored, key=lambda t: t[0]) if d <= radius][:50]
        return JsonResponse([spot_dict(s, home_ids, s.n) for s in results], safe=False)

    if request.method == 'POST':
        data = body(request)
        name = (data.get('name') or '').strip()
        if not 2 <= len(name) <= 120:
            return JsonResponse({'error': 'Give the spot a name (2 to 120 characters)'}, status=400)
        kind = data.get('kind') or 'sea'
        if kind not in dict(DiveSpot.KINDS):
            return JsonResponse({'error': 'Invalid kind'}, status=400)
        ll = parse_lat_lng(data.get('lat'), data.get('lng'))
        if not ll:
            return JsonResponse({'error': 'Pick the spot on the map'}, status=400)
        lat, lng = round(ll[0], 5), round(ll[1], 5)
        # De-duplicate: same name within ~1 km is the same spot.
        for s in DiveSpot.objects.filter(name__iexact=name).filter(
            bounding_box_q(lat, lng, SPOT_DEDUPE_KM, 'lat', 'lng')
        ):
            if haversine_km(lat, lng, s.lat, s.lng) <= SPOT_DEDUPE_KM:
                return JsonResponse({**spot_dict(s, home_ids), 'existing': True})
        spot = DiveSpot.objects.create(
            name=name, kind=kind, lat=lat, lng=lng,
            country=(data.get('country') or '').strip()[:80], created_by_id=uid,
        )
        return JsonResponse(spot_dict(spot, home_ids), status=201)

    return JsonResponse({'error': 'Method not allowed'}, status=405)


@csrf_exempt
@require_auth
def spot_home(request, id):
    uid = request.user_id
    if request.method == 'POST':
        if not DiveSpot.objects.filter(id=id).exists():
            return JsonResponse({'error': 'Spot not found'}, status=404)
        if UserSpot.objects.filter(user_id=uid, spot_id=id).exists():
            return JsonResponse({'success': True})
        if UserSpot.objects.filter(user_id=uid).count() >= MAX_HOME_SPOTS:
            return JsonResponse({'error': f'You can have up to {MAX_HOME_SPOTS} home spots'}, status=400)
        try:
            UserSpot.objects.create(user_id=uid, spot_id=id)
        except IntegrityError:
            pass
        return JsonResponse({'success': True})
    if request.method == 'DELETE':
        UserSpot.objects.filter(user_id=uid, spot_id=id).delete()
        return JsonResponse({'success': True})
    return JsonResponse({'error': 'Method not allowed'}, status=405)


# ── Divers near you ──────────────────────────────────────────────────────────

NEARBY_PAGE_SIZE = 50

@require_auth
def nearby(request):
    uid = request.user_id
    me = User.objects.get(id=uid)
    radius = _radius(request)
    discipline = request.GET.get('discipline') or ''
    cert = request.GET.get('cert') or ''
    try:
        min_depth = int(request.GET.get('min_depth') or 0)
    except ValueError:
        min_depth = 0

    my_spots = dict(DiveSpot.objects.filter(divers__user_id=uid).values_list('id', 'name'))
    has_home = me.home_lat is not None
    if not has_home and not my_spots:
        return JsonResponse({'needs_setup': True, 'divers': [], 'radius': radius})

    hidden = blocked_ids(uid) | {uid}

    shared = {}  # user id -> [spot names]
    for other_id, spot_id in UserSpot.objects.filter(spot_id__in=my_spots).values_list('user_id', 'spot_id'):
        if other_id not in hidden:
            shared.setdefault(other_id, []).append(my_spots[spot_id])

    cand_q = Q(id__in=shared.keys())
    if has_home:
        cand_q |= bounding_box_q(me.home_lat, me.home_lng, radius, 'home_lat', 'home_lng')
    candidates = User.objects.filter(cand_q, discoverable=True).exclude(id__in=hidden)

    rows = []
    for u in candidates:
        dist = None
        if has_home and u.home_lat is not None:
            dist = haversine_km(me.home_lat, me.home_lng, u.home_lat, u.home_lng)
        spots_in_common = sorted(shared.get(u.id, []))
        if not spots_in_common and (dist is None or dist > radius):
            continue
        ds = _json_list(u.disciplines)
        certs = _json_list(u.certifications)
        if discipline and discipline not in ds:
            continue
        if cert and cert not in certs:
            continue
        if min_depth and (u.comfort_depth or 0) < min_depth:
            continue
        rows.append((u, dist, spots_in_common, ds, certs))

    rows.sort(key=lambda r: (-len(r[2]), r[1] if r[1] is not None else float('inf'), r[0].username.lower()))
    total = len(rows)
    try:
        offset = max(0, int(request.GET.get('offset') or 0))
    except ValueError:
        offset = 0
    rows = rows[offset:offset + NEARBY_PAGE_SIZE]
    status = _buddy_status(uid, [r[0].id for r in rows])
    return JsonResponse({
        'needs_setup': False,
        'radius': radius,
        'total': total,
        'offset': offset,
        'has_more': offset + len(rows) < total,
        'divers': [{
            **_mini_user(u),
            'home_area': u.home_area,
            'distance_band': distance_band(dist),
            'shared_spots': spots_in_common,
            'disciplines': ds,
            'certifications': certs,
            'comfort_depth': u.comfort_depth,
            'buddy_status': status.get(u.id),
        } for u, dist, spots_in_common, ds, certs in rows],
    })


# ── Looking for a buddy posts ────────────────────────────────────────────────

def _post_dict(post, uid, me, home_ids, replied_ids):
    d = {
        'id': post.id,
        'author': _mini_user(post.author),
        'spot': {'id': post.spot.id, 'name': post.spot.name, 'kind': post.spot.kind},
        'dive_date': post.dive_date.isoformat(),
        'discipline': post.discipline,
        'target_depth': post.target_depth,
        'note': post.note,
        'closed': post.closed,
        'reply_count': post.n_replies,
        'replied': post.id in replied_ids,
        'is_mine': post.author_id == uid,
        'at_home_spot': post.spot_id in home_ids,
        'distance_band': distance_band(
            haversine_km(me.home_lat, me.home_lng, post.spot.lat, post.spot.lng)
        ) if me.home_lat is not None else None,
    }
    if post.author_id == uid:
        d['replies'] = [_mini_user(r.user) for r in post.replies.select_related('user').order_by('created_at')]
    return d


@csrf_exempt
@require_auth
def buddy_posts(request):
    uid = request.user_id
    me = User.objects.get(id=uid)
    home_ids = set(UserSpot.objects.filter(user_id=uid).values_list('spot_id', flat=True))

    if request.method == 'GET':
        radius = _radius(request)
        today = date.today()
        relevant = Q(author_id=uid) | Q(spot_id__in=home_ids)
        if me.home_lat is not None:
            relevant |= bounding_box_q(me.home_lat, me.home_lng, radius, 'spot__lat', 'spot__lng')
        qs = (BuddyPost.objects.filter(relevant, dive_date__gte=today, closed=False)
              .exclude(author_id__in=blocked_ids(uid))
              .select_related('author', 'spot')
              .annotate(n_replies=Count('replies'))
              .order_by('dive_date', 'created_at'))
        posts = []
        for p in qs[:200]:
            if (p.author_id != uid and p.spot_id not in home_ids and me.home_lat is not None
                    and haversine_km(me.home_lat, me.home_lng, p.spot.lat, p.spot.lng) > radius):
                continue
            posts.append(p)
        replied = set(BuddyPostReply.objects.filter(user_id=uid, post__in=posts).values_list('post_id', flat=True))
        return JsonResponse({
            'needs_setup': me.home_lat is None and not home_ids,
            'safety_tip': SAFETY_TIP,
            'posts': [_post_dict(p, uid, me, home_ids, replied) for p in posts[:100]],
        })

    if request.method == 'POST':
        data = body(request)
        try:
            spot = DiveSpot.objects.get(id=int(data.get('spot_id')))
        except (TypeError, ValueError, DiveSpot.DoesNotExist):
            return JsonResponse({'error': 'Pick a spot'}, status=400)
        try:
            dive_date = date.fromisoformat(data.get('dive_date') or '')
        except (TypeError, ValueError):
            return JsonResponse({'error': 'Pick a date'}, status=400)
        today = date.today()
        if not today <= dive_date <= today + timedelta(days=MAX_POST_DAYS_AHEAD):
            return JsonResponse({'error': f'Date must be within the next {MAX_POST_DAYS_AHEAD} days'}, status=400)
        discipline = data.get('discipline')
        if discipline not in DISCIPLINES:
            return JsonResponse({'error': 'Pick a discipline'}, status=400)
        td = data.get('target_depth')
        if td in (None, ''):
            td = None
        else:
            try:
                td = int(td)
            except (TypeError, ValueError):
                return JsonResponse({'error': 'Invalid depth'}, status=400)
            if not 0 <= td <= 300:
                return JsonResponse({'error': 'Depth must be between 0 and 300 m'}, status=400)
        if BuddyPost.objects.filter(author_id=uid, closed=False, dive_date__gte=today).count() >= MAX_OPEN_POSTS:
            return JsonResponse({'error': f'You can have up to {MAX_OPEN_POSTS} open posts'}, status=400)
        post = BuddyPost.objects.create(
            author_id=uid, spot=spot, dive_date=dive_date, discipline=discipline,
            target_depth=td, note=(data.get('note') or '').strip()[:500],
        )
        post = BuddyPost.objects.select_related('author', 'spot').annotate(n_replies=Count('replies')).get(id=post.id)
        return JsonResponse(_post_dict(post, uid, me, home_ids, set()), status=201)

    return JsonResponse({'error': 'Method not allowed'}, status=405)


@csrf_exempt
@require_auth
def buddy_post_detail(request, id):
    if request.method != 'DELETE':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    updated = BuddyPost.objects.filter(id=id, author_id=request.user_id).update(closed=True)
    if not updated:
        return JsonResponse({'error': 'Not found'}, status=404)
    return JsonResponse({'success': True})


@csrf_exempt
@require_auth
def buddy_post_reply(request, id):
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    uid = request.user_id
    try:
        post = BuddyPost.objects.select_related('author').get(id=id, closed=False, dive_date__gte=date.today())
    except BuddyPost.DoesNotExist:
        return JsonResponse({'error': 'Post not found'}, status=404)
    if post.author_id == uid or is_blocked_between(uid, post.author_id):
        return JsonResponse({'error': "Can't reply to this post"}, status=400)
    me = User.objects.get(id=uid)
    try:
        with transaction.atomic():
            BuddyPostReply.objects.create(post=post, user_id=uid)
    except IntegrityError:
        return JsonResponse({'error': 'Already replied'}, status=400)

    Notification.objects.create(recipient_id=post.author_id, actor_id=uid, type='buddy_post_reply', buddy_post=post)
    send_notification_email(post.author, me, 'buddy_post_reply')

    # Answering a post is also a buddy request, unless the two are already connected.
    request_sent = False
    if not BuddyRequest.objects.filter(
        Q(sender_id=uid, receiver_id=post.author_id) | Q(sender_id=post.author_id, receiver_id=uid)
    ).exists():
        br = BuddyRequest.objects.create(sender_id=uid, receiver_id=post.author_id)
        Notification.objects.create(recipient_id=post.author_id, actor_id=uid, type='buddy_request', buddy_request=br)
        request_sent = True
    return JsonResponse({'success': True, 'buddy_request_sent': request_sent})


# ── Blocks ───────────────────────────────────────────────────────────────────

@require_auth
def blocks(request):
    rows = Block.objects.filter(blocker_id=request.user_id).select_related('blocked').order_by('-created_at')
    return JsonResponse([_mini_user(b.blocked) for b in rows], safe=False)


@csrf_exempt
@require_auth
def block_user(request, user_id):
    uid = request.user_id
    if request.method == 'POST':
        if user_id == uid:
            return JsonResponse({'error': "Can't block yourself"}, status=400)
        if not User.objects.filter(id=user_id).exists():
            return JsonResponse({'error': 'User not found'}, status=404)
        Block.objects.get_or_create(blocker_id=uid, blocked_id=user_id)
        # Blocking also ends any buddy connection or pending request (guess).
        BuddyRequest.objects.filter(
            Q(sender_id=uid, receiver_id=user_id) | Q(sender_id=user_id, receiver_id=uid)
        ).delete()
        return JsonResponse({'success': True})
    if request.method == 'DELETE':
        Block.objects.filter(blocker_id=uid, blocked_id=user_id).delete()
        return JsonResponse({'success': True})
    return JsonResponse({'error': 'Method not allowed'}, status=405)
