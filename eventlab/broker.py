"""Kafka transport. Acknowledged writes, explicit topics, and real broker offsets."""

import json
import os
import threading

from .domain import DLQ, GROUPS, PARTITIONS, TOPIC, DeploymentEvent


class Broker:
    def __init__(self, bootstrap=None):
        from confluent_kafka import Producer
        from confluent_kafka.admin import AdminClient

        self.bootstrap = bootstrap or os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092")
        self.admin = AdminClient({"bootstrap.servers": self.bootstrap})
        self.producer = Producer({
            "bootstrap.servers": self.bootstrap,
            "enable.idempotence": True,
            "acks": "all",
            "partitioner": "murmur2_random",
            "delivery.timeout.ms": 8000,
            "request.timeout.ms": 5000,
            "message.max.bytes": 32768,
        })
        self.lock = threading.Lock()

    def send(self, topic: str, key: bytes, value: bytes) -> dict:
        delivery = []
        with self.lock:
            self.producer.produce(topic, key=key, value=value,
                                  on_delivery=lambda err, msg: delivery.append((err, msg)))
            pending = self.producer.flush(10)
            if pending or len(delivery) != 1 or delivery[0][0] is not None:
                raise RuntimeError("broker acknowledgment not confirmed")
            msg = delivery[0][1]
            return {"topic": msg.topic(), "partition": msg.partition(), "offset": msg.offset()}

    def publish(self, event: DeploymentEvent) -> dict:
        return self.send(TOPIC, event.key(), event.wire())

    def poison(self) -> dict:
        return self.send(TOPIC, b"invalid-lab-event", b'{"schema_version":999,"lab_drill":true}')

    def dead_letter(self, metadata: dict) -> dict:
        key = f"{metadata['consumer']}:{metadata['partition']}:{metadata['offset']}"
        return self.send(DLQ, key.encode("ascii"), json.dumps(metadata).encode("utf-8"))

    def topics(self):
        from confluent_kafka import KafkaError, KafkaException
        from confluent_kafka.admin import NewTopic

        configs = {"retention.ms": "604800000", "retention.bytes": "67108864",
                   "cleanup.policy": "delete", "max.message.bytes": "32768"}
        futures = self.admin.create_topics(
            [NewTopic(name, num_partitions=PARTITIONS, replication_factor=1, config=configs)
             for name in (TOPIC, DLQ)], request_timeout=15)
        for future in futures.values():
            try:
                future.result(20)
            except KafkaException as exc:
                if exc.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                    raise
        self.ready()

    def ready(self):
        md = self.admin.list_topics(timeout=4)
        for name in (TOPIC, DLQ):
            t = md.topics.get(name)
            if t is None or t.error is not None or len(t.partitions) != PARTITIONS:
                raise RuntimeError("topic missing or partition count differs")
            if any(p.error is not None or p.leader < 0 for p in t.partitions.values()):
                raise RuntimeError("topic partition unavailable")

    def snapshot(self):
        from confluent_kafka import ConsumerGroupTopicPartitions, KafkaException, TopicPartition
        from confluent_kafka.admin import OffsetSpec

        keys = [TopicPartition(TOPIC, p) for p in range(PARTITIONS)]
        all_keys = keys + [TopicPartition(DLQ, p) for p in range(PARTITIONS)]
        # Fetch both ends: a never-started group's effective earliest position may not be zero.
        latest = self.admin.list_offsets({p: OffsetSpec.latest() for p in all_keys}, request_timeout=4)
        earliest = self.admin.list_offsets({p: OffsetSpec.earliest() for p in all_keys}, request_timeout=4)
        end_offsets = {(p.topic, p.partition): f.result(5).offset for p, f in latest.items()}
        start_offsets = {(p.topic, p.partition): f.result(5).offset for p, f in earliest.items()}
        ends = {p: end_offsets[TOPIC, p] for p in range(PARTITIONS)}
        starts = {p: start_offsets[TOPIC, p] for p in range(PARTITIONS)}
        dlq_records = sum(max(0, end_offsets[DLQ, p] - start_offsets[DLQ, p]) for p in range(PARTITIONS))
        groups = {}
        for name in GROUPS:
            group_id = f"eventlab-{name}-v1"
            try:
                result = self.admin.list_consumer_group_offsets(
                    [ConsumerGroupTopicPartitions(group_id, keys)], request_timeout=4
                )[group_id].result(5)
                if any(p.error is not None for p in result.topic_partitions):
                    raise RuntimeError("offset lookup failed")
                committed = {p.partition: p.offset for p in result.topic_partitions}
                partitions = []
                for partition in range(PARTITIONS):
                    offset = committed.get(partition, -1)
                    effective = max(starts[partition], offset)
                    partitions.append({"partition": partition, "earliest": starts[partition],
                                       "end": ends[partition], "committed": offset if offset >= 0 else None,
                                       "lag": max(0, ends[partition] - effective),
                                       "retention_gap": offset >= 0 and offset < starts[partition]})
                groups[name] = {"group_id": group_id, "lag": sum(p["lag"] for p in partitions),
                                "partitions": partitions}
            except (KafkaException, OSError, RuntimeError):
                groups[name] = {"group_id": group_id, "lag": None, "partitions": []}
        return {"available": True, "topic": TOPIC, "partitions": PARTITIONS, "groups": groups,
                "dlq_records": dlq_records}

    def consumer(self, group):
        from confluent_kafka import Consumer

        return Consumer({
            "bootstrap.servers": self.bootstrap,
            "group.id": f"eventlab-{group}-v1",
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "auto.offset.reset": "earliest",
            "allow.auto.create.topics": False,
            "max.poll.interval.ms": 120000,
            "session.timeout.ms": 15000,
        })
