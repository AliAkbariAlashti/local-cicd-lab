import json
import logging
import signal
import threading

from .agent import Agent, DeploymentError, RegistryUnavailable
from .config import parse_args


def main(argv=None):
    config, args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())
    agent = Agent(config, stop=stop)
    try:
        if args.status:
            print(json.dumps(agent.status(), indent=2))
            return 0
        with agent.store.lock():
            backoff = config.poll_seconds
            retry = args.retry
            while not stop.is_set():
                try:
                    ok = agent.cycle(retry=retry)
                    backoff = config.poll_seconds
                except RegistryUnavailable as exc:
                    logging.warning("%s; retry in %.1fs", exc, backoff)
                    ok = True  # No candidate is a recoverable no-deploy condition.
                    backoff = min(max(backoff * 2, config.poll_seconds), 300)
                except Exception:
                    logging.exception("reconciliation error; polling will continue")
                    ok = False
                    backoff = min(max(backoff * 2, config.poll_seconds), 300)
                retry = False
                if args.once:
                    return 0 if ok else 1
                stop.wait(backoff)
        logging.info("graceful shutdown complete")
        return 0
    except (DeploymentError, OSError, ValueError) as exc:
        logging.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
