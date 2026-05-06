# profiles/notifications.py

from .models import Notification


def notify_flower(actor, artwork):
    """Notify artwork owner when someone flowers their piece."""
    owner = artwork.creator  # adjust to your actual field name

    if owner == actor:
        return  # don't notify yourself

    Notification.objects.create(
        user       = owner,
        actor      = actor,
        notif_type = 'flower',
        artwork    = artwork,
        message    = f'{actor.username} flowered your artwork "{artwork.title}"',
    )


def notify_follow(actor, target_user):
    """Notify a user when someone follows them."""
    if actor == target_user:
        return

    Notification.objects.create(
        user       = target_user,
        actor      = actor,
        notif_type = 'follow',
        message    = f"{actor.username} started following you",
    )