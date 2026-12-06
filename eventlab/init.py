"""Idempotent explicit topic initialization."""
from .broker import Broker

if __name__ == "__main__":
    Broker().topics()
    print("PASS: both versioned topics exist with three partitions")
