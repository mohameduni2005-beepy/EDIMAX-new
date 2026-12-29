import time
from datetime import datetime

import common


def main():
    common.set_status("Schedule service started")
    while True:
        wait = common.MAX_SLEEP
        try:
            cfg = common.load_json(common.CFG_FILE, {})
            state = common.load_json(common.STATE_FILE, {})
            now = datetime.now()
            events = common.due_events(cfg, state, now)
            if events:
                key, enable = events[0]
                label = "ON" if enable else "OFF"
                err = common.apply_settings(enable)
                if err:
                    # Not marked as done, so it is retried while still inside the time window
                    common.set_status(f"{now:%H:%M} guest {label} failed: {err}. Retrying later.")
                    wait = common.RETRY_SECONDS
                else:
                    state[key] = now.strftime("%Y-%m-%d")
                    common.save_json(common.STATE_FILE, state)
                    common.set_status(f"Last: guest {label} at {now:%H:%M} (done)")
                    wait = 90  # router is restarting, give it time
            else:
                # Sleep until the next event (at most one hour), no polling in between
                secs = common.seconds_until_next(cfg, state, now)
                if secs is not None:
                    wait = min(common.MAX_SLEEP, max(30, secs))
        except Exception as e:
            common.set_status(f"Service error: {e}")
            wait = common.RETRY_SECONDS
        time.sleep(wait)


main()
