class SilenceMonitor:
    def __init__(self, now, seconds=60):
        self.last_audio = now
        self.seconds = seconds
        self.sent = False

    def update(self, now, peak):
        if peak is not None and peak >= 0.001:
            self.last_audio = now
            self.sent = False
        elif not self.sent and now - self.last_audio >= self.seconds:
            self.sent = True
            return True
        return False
