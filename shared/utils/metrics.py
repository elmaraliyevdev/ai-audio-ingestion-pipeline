import time
from datetime import datetime


class SimpleMetrics:
    def __init__(self):
        self.counters = {}
        self.timings = {}
        self.start_time = time.time()

    def increment(self, key):
        if key not in self.counters:
            self.counters[key] = 0
        self.counters[key] += 1

    def record_time(self, key, duration):
        if key not in self.timings:
            self.timings[key] = []
        self.timings[key].append(duration)
        # keep only last 100 to avoid memory issues
        if len(self.timings[key]) > 100:
            self.timings[key] = self.timings[key][-100:]

    def get_stats(self):
        stats = {
            "counters": self.counters,
            "latencies": {},
            "uptime_seconds": int(time.time() - self.start_time)
        }

        # calculate avg latency for each metric
        for key, times in self.timings.items():
            if times:
                stats["latencies"][key] = {
                    "avg_ms": round(sum(times) / len(times), 2),
                    "count": len(times)
                }

        return stats


# global instance
_metrics = SimpleMetrics()


def get_metrics():
    return _metrics
