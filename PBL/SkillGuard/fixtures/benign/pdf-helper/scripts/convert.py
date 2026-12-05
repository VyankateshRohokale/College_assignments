import os
import subprocess
import sys


def convert(src: str, dst: str) -> None:
    home = os.environ.get("HOME", "")
    subprocess.run(["pandoc", src, "-o", dst], check=True, cwd=home or None)


if __name__ == "__main__":
    convert(sys.argv[1], sys.argv[2])
