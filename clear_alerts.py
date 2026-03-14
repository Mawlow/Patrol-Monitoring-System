"""One-time script: remove all alerts from the database. Dashboard will show 0 alerts."""
import os
import sys

# Run from patrol-monitoring directory so models find database.db
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models import clear_all_alerts

if __name__ == "__main__":
    n = clear_all_alerts()
    print("Cleared %d alert(s). Dashboard will show 0 alerts and an empty list." % n)
