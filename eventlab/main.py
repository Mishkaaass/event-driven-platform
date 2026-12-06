"""Runtime assembly; secrets are injected by the local launcher."""
import os

from .api import create_app
from .broker import Broker
from .store import Store

app = create_app(Store("api"), Broker(), os.environ["LAB_TOKEN"], os.getenv("APP_GIT_SHA", "local"))
