"""Expected infrastructure errors; unexpected programming errors must surface."""

from confluent_kafka import KafkaException
from psycopg import Error as DatabaseError

# Broker acknowledgment and schema-readiness checks can raise RuntimeError;
# producer queue exhaustion raises BufferError; timeouts are OSError subclasses.
# Never treat arbitrary programming errors as routine backend outages.
BACKEND_ERRORS = (KafkaException, DatabaseError, OSError, RuntimeError, BufferError)
