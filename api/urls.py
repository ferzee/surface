from django.urls import path
from . import account_views, nearby_views, views

urlpatterns = [
    # Auth
    path('auth/register', views.register),
    path('auth/login', views.login),
    path('auth/forgot', account_views.forgot_password),
    path('auth/reset', account_views.reset_password),
    # Users
    path('users/me/avatar', views.upload_avatar),
    path('users/me', views.me),
    path('users/search', views.search_users),
    path('users/<int:id>', views.get_user),
    # Posts
    path('posts/feed', views.feed),
    path('posts/user/<int:id>', views.user_posts),
    path('posts', views.posts),
    path('posts/<int:id>', views.post_detail),
    path('posts/<int:id>/like', views.like_post),
    path('posts/<int:id>/comments', views.comments),
    # Dives
    path('dives', views.dives),
    path('dives/user/<int:id>', views.user_dives),
    path('dives/<int:id>', views.dive_detail),
    # Buddies
    path('buddies', views.buddies),
    path('buddies/requests', views.buddy_requests_list),
    path('buddies/request/<int:id>', views.buddy_request),
    path('buddies/<int:id>', views.remove_buddy),
    # Events
    path('events', views.events),
    path('events/<int:id>/participate', views.event_participate),
    path('events/<int:id>', views.event_detail),
    # Inbox / Messages
    path('notifications/<int:id>/read', views.notification_read),
    path('inbox', views.inbox),
    path('inbox/unread', views.inbox_unread),
    path('inbox/read', views.inbox_mark_read),
    path('messages/<int:user_id>', views.conversation),
    # Nearby discovery
    path('nearby', nearby_views.nearby),
    path('nearby/me', nearby_views.nearby_me),
    path('spots', nearby_views.spots),
    path('spots/<int:id>/home', nearby_views.spot_home),
    path('buddy-posts', nearby_views.buddy_posts),
    path('buddy-posts/<int:id>', nearby_views.buddy_post_detail),
    path('buddy-posts/<int:id>/reply', nearby_views.buddy_post_reply),
    path('blocks', nearby_views.blocks),
    path('blocks/<int:user_id>', nearby_views.block_user),
    # Reports
    path('reports', account_views.reports),
]
