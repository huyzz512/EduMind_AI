"""Optional Redis notification. Database, NOT Redis, is the durable job queue."""
import logging

logger = logging.getLogger(__name__)
CHANNEL = "edumind:v2:jobs"


def publish_wakeup(redis_url: str | None) -> None:
    if not redis_url:
        return
    try:
        import redis  # Optional in hotfix images: polling still works.
        r = redis.Redis.from_url(redis_url, socket_connect_timeout=1, socket_timeout=1)
        r.publish(CHANNEL, "wake")
        r.close()
    except Exception:
        logger.warning("v2_redis_unavailable_using_polling")


def make_subscriber(redis_url: str | None):
    if not redis_url:
        return None
    try:
        import redis
        client = redis.Redis.from_url(redis_url, socket_connect_timeout=1, socket_timeout=1)
        pubsub = client.pubsub(ignore_subscribe_messages=True)
        pubsub.subscribe(CHANNEL)
        return (client, pubsub)
    except Exception:
        logger.warning("v2_redis_unavailable_using_polling")
        return None
