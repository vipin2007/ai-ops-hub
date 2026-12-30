import json
import logging
import os
import threading
import time
from typing import Callable, Optional

from kafka import KafkaConsumer
from kafka.errors import KafkaError

logger = logging.getLogger("ai_ops_hub.kafka")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "ai-ops-events")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "ai-ops-consumer-group")
SECURITY_PROTOCOL = os.getenv("KAFKA_SECURITY_PROTOCOL", "PLAINTEXT")

_stop_event = threading.Event()
_consumer_thread: Optional[threading.Thread] = None


def _build_consumer() -> KafkaConsumer:
    """Create a KafkaConsumer configured for local PLAINTEXT or cloud SASL_SSL."""
    kwargs = {
        "bootstrap_servers": [s.strip() for s in KAFKA_BOOTSTRAP_SERVERS.split(",") if s.strip()],
        "group_id": KAFKA_GROUP_ID,
        "auto_offset_reset": "earliest",
        "enable_auto_commit": False,
        "key_deserializer": lambda k: k.decode("utf-8") if k else None,
        "value_deserializer": lambda v: json.loads(v.decode("utf-8")) if v else None,
        "security_protocol": SECURITY_PROTOCOL,
        "consumer_timeout_ms": 1000,
    }

    if SECURITY_PROTOCOL == "SASL_SSL":
        kwargs.update({
            "sasl_mechanism": os.getenv("KAFKA_SASL_MECHANISM", "SCRAM-SHA-256"),
            "sasl_plain_username": os.getenv("KAFKA_USERNAME"),
            "sasl_plain_password": os.getenv("KAFKA_PASSWORD"),
            "ssl_cafile": os.getenv("KAFKA_SSL_CAFILE", "/etc/secrets/ca.pem"),
        })

    return KafkaConsumer(KAFKA_TOPIC, **kwargs)


def default_event_handler(key: Optional[str], value: dict, partition: int, offset: int) -> None:
    logger.info(
        "[kafka] consumed key=%s partition=%d offset=%d payload=%s",
        key,
        partition,
        offset,
        value,
    )


def _consume_loop(handle_event: Callable) -> None:
    while not _stop_event.is_set():
        consumer: Optional[KafkaConsumer] = None
        try:
            consumer = _build_consumer()
            logger.info(
                "[kafka] listening on topic=%s group=%s protocol=%s",
                KAFKA_TOPIC,
                KAFKA_GROUP_ID,
                SECURITY_PROTOCOL,
            )

            while not _stop_event.is_set():
                records = consumer.poll(timeout_ms=1000)
                if not records:
                    continue

                for topic_partition, messages in records.items():
                    for msg in messages:
                        handle_event(msg.key, msg.value, msg.partition, msg.offset)
                    consumer.commit()

        except KafkaError as exc:
            logger.error("[kafka] broker error: %s - retrying in 5s", exc)
            time.sleep(5)
        except Exception as exc:
            logger.exception("[kafka] unexpected consumer error: %s - retrying in 5s", exc)
            time.sleep(5)
        finally:
            if consumer is not None:
                try:
                    consumer.close()
                except Exception:
                    pass


def start_kafka_consumer(handle_event: Callable = default_event_handler) -> None:
    global _consumer_thread
    if _consumer_thread and _consumer_thread.is_alive():
        return

    _stop_event.clear()
    _consumer_thread = threading.Thread(
        target=_consume_loop,
        args=(handle_event,),
        name="kafka-consumer-thread",
        daemon=True,
    )
    _consumer_thread.start()


def stop_kafka_consumer(timeout: float = 5.0) -> None:
    _stop_event.set()
    if _consumer_thread and _consumer_thread.is_alive():
        _consumer_thread.join(timeout=timeout)
    logger.info("[kafka] consumer stopped cleanly")
