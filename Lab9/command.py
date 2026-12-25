import argparse
import time
from pc import protocol, publish
from protocol import COMMAND


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["ECO_ON", "ECO_OFF"], type=str.upper)
    args = parser.parse_args()
    body = f"{args.mode}:{time.time_ns() // 1_000_000}".encode()
    print("CMD", args.mode)
    publish(COMMAND, protocol().pack(COMMAND, body))


if __name__ == "__main__":
    main()
