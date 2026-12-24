"""Artist artwork selection shared by terminal and shell callers."""
import argparse
from pathlib import Path
import sys

from gupload_routing import IMAGE_EXT, get_image_type

def discover_artwork(directory):
    """Covers recurse; artist logos/photos belong at the artist root.

    Symlinked files and directories are excluded, so discovery stays in this tree.
    """
    root = Path(directory).expanduser().absolute()
    if not root.is_dir():
        raise ValueError(f'Artist folder not found: {root}')
    found = []
    for path in root.rglob('*'):
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in IMAGE_EXT:
            continue
        role = get_image_type(path.name)
        if role == 'cover' or role in {'logo', 'artist'} and path.parent == root:
            found.append(str(path))
    return sorted(found)


def main(argv=None):
    parser = argparse.ArgumentParser(description='List artist artwork for offline upload planning')
    parser.add_argument('directory')
    parser.add_argument('--null', action='store_true', help='Separate paths with NUL bytes')
    args = parser.parse_args(argv)
    try:
        paths = discover_artwork(args.directory)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.null:
        for path in paths:
            sys.stdout.buffer.write(path.encode('utf-8') + b'\0')
    else:
        for path in paths:
            print(path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
