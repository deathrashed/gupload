"""Destination decisions from source facts; this module does no source I/O."""
from dataclasses import dataclass
import os
import re


IMAGE_EXT = {".png",".jpg",".jpeg",".webp",".gif",".tif",".tiff",".bmp",".svg",".heic",".avif"}

DEFAULT_TAXONOMY_RULES = [
    {"match": r"^(licen[cs]e|copying|unlicense|notice)(\..*)?$", "path": "files/licenses"},
    {"match": r"\.(ico|icns)$", "path": "icons"},
]


@dataclass(frozen=True)
class SourceFacts:
    category: str
    metadata: tuple = (None, None)
    package: tuple = (False, None, None)


def sanitize_filename(name: str, preserve_spaces: bool = False) -> str:
    """Sanitize filename for safe filesystem usage.
    
    Args:
        name: Original filename
        preserve_spaces: If True, keep spaces (for titles). If False, replace with hyphens.
    """
    name = name.strip()
    if not preserve_spaces:
        # Standard sanitization: replace spaces with hyphens, remove invalid chars
        name = name.replace(" ", "-")
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", name)
        name = re.sub(r"-{2,}", "-", name).strip("-")
    else:
        # For titles, keep spaces but remove invalid filesystem chars
        # Keep apostrophes and common punctuation used in song titles
        name = re.sub(r'[<>:"|?*\\]', "", name)
        name = re.sub(r"\s+", " ", name)  # Collapse multiple spaces
        # Remove leading/trailing spaces and periods
        name = name.strip(" .")
    return name or "file"


def is_generic_filename(filename):
    """Check if filename is a generic/common name that might conflict."""
    base = os.path.splitext(filename)[0].lower()
    generic_names = {"logo", "artist", "cover", "artwork", "art", "image", "photo", "picture", "pic", "img"}
    return base in generic_names


def get_image_type(filename):
    """Determine image type from filename. Returns 'cover', 'logo', 'artist', or None."""
    base = os.path.splitext(filename)[0].lower()
    if base in {"cover", "artwork", "art"}:
        return "cover"
    elif base in {"logo"}:
        return "logo"
    elif base in {"artist"}:
        return "artist"
    return None


def extract_album_from_path(path):
    """Extract album name from file path. Returns album directory name or None."""
    parent_dir = os.path.dirname(path)
    if not parent_dir or parent_dir == "/":
        return None
    
    # Get the parent directory (should be the album folder)
    album_dir = os.path.basename(parent_dir)
    
    # Check if it looks like an album directory (contains year pattern like "1993 - " or "2025 - ")
    if re.match(r"^\d{4}\s*-\s*.+", album_dir):
        return album_dir
    
    return None


def extract_artist_from_path(path, skip_album_dirs=True):
    """Extract artist name from file path. Returns the artist directory name or None.
    
    Args:
        path: File path
        skip_album_dirs: If True, skip directories that look like album folders
                        (e.g., "1993 - Represent", "2025 - Destination Extinction")
    """
    # Get the parent directory (the directory containing the file)
    parent_dir = os.path.dirname(path)
    if not parent_dir or parent_dir == "/":
        return None
    
    # Get the last component of the path (the folder containing the file)
    candidate = os.path.basename(parent_dir)
    
    # Check if this looks like an album directory (contains year pattern like "1993 - " or "2025 - ")
    if skip_album_dirs and re.match(r"^\d{4}\s*-\s*.+", candidate):
        # This is an album folder, go up one more level to get artist
        grandparent = os.path.dirname(parent_dir)
        if grandparent and grandparent != "/":
            candidate = os.path.basename(grandparent)
        else:
            return None
    
    # Skip if it's just a single letter (like "C", "E", "F" in the path structure)
    if len(candidate) <= 1:
        # Try going up one more level
        great_grandparent = os.path.dirname(os.path.dirname(parent_dir))
        if great_grandparent and great_grandparent != "/":
            candidate = os.path.basename(great_grandparent)
        else:
            return None
    
    return candidate if candidate else None


def sanitize_artist_name(name: str) -> str:
    """Sanitize artist name for filename prefix - compact format (no hyphens)."""
    # Remove special characters, keep alphanumeric only
    name = re.sub(r"[^A-Za-z0-9\s]+", "", name)
    # Remove extra spaces
    name = re.sub(r"\s+", "", name)
    # Lowercase
    return name.lower()


def remove_track_number(filename: str) -> str:
    """Remove leading track number patterns like '01. ', '02.', '1. ', etc."""
    # Match patterns like: "01. ", "02.", "1. ", "10. ", etc.
    # This removes leading numbers followed by optional space and dot
    cleaned = re.sub(r"^\d{1,3}\.?\s*", "", filename)
    return cleaned.strip()


def sanitize_repo_path(raw: str) -> str:
    """Sanitize a user-supplied repo-relative folder path for --path.

    Strips surrounding whitespace/slashes, collapses repeated slashes,
    and drops any '..' / '.' segments (no parent traversal, no absolute
    escape). Raises ValueError if nothing usable remains.
    """
    raw = raw.strip().strip("/")
    parts = [p for p in raw.split("/") if p not in ("", ".", "..")]
    cleaned = "/".join(parts)
    if not cleaned:
        raise ValueError("Empty or invalid path after sanitization.")
    return cleaned


def taxonomy_path_for(cfg, path: str):
    """Return a taxonomy folder (e.g. 'files/licenses') for a file, or None.

    Rules are regexes tested case-insensitively against the basename. User
    rules from cfg['taxonomy_rules'] are checked before the built-in ones.
    """
    name = os.path.basename(path)
    rules = list(cfg.get("taxonomy_rules") or []) + DEFAULT_TAXONOMY_RULES
    for rule in rules:
        try:
            if re.search(rule["match"], name, re.IGNORECASE):
                return rule["path"].strip("/").lower()
        except (KeyError, re.error):
            continue
    return None


def get_script_language_subfolder(ext: str) -> str:
    """Get language subfolder name for a script file extension."""
    ext_lower = ext.lower()
    language_map = {
        ".py": "Python",
        ".pyw": "Python",
        ".go": "Go",
        ".rb": "Ruby",
        ".applescript": "Applescript",
        ".scpt": "Applescript",
        ".js": "JavaScript",
        ".ts": "TypeScript",
        ".jsx": "JavaScript",
        ".tsx": "TypeScript",
        ".sh": "Shell",
        ".bash": "Shell",
        ".zsh": "Shell",
        ".fish": "Shell",
        ".php": "PHP",
        ".lua": "Lua",
        ".pl": "Perl",
        ".pm": "Perl",
        ".r": "R",
        ".R": "R",
        ".swift": "Swift",
        ".rs": "Rust",
        ".java": "Java",
        ".c": "C",
        ".cpp": "C++",
        ".cc": "C++",
        ".cxx": "C++",
        ".h": "C",
        ".hpp": "C++",
        ".cs": "C#",
        ".m": "Objective-C",
        ".mm": "Objective-C++",
        ".kt": "Kotlin",
        ".scala": "Scala",
        ".clj": "Clojure",
        ".vim": "Vim",
        ".ps1": "PowerShell",
        ".psm1": "PowerShell",
        ".psd1": "PowerShell",
        ".bat": "Batch",
        ".cmd": "Batch",
    }
    return language_map.get(ext_lower, "Scripts")


def route_destination(cfg, local_path, facts, custom_name=None, override_path=None):
    """Choose a destination from recorded source facts without filesystem access."""
    cat = facts.category
    if override_path is None:
        # Taxonomy rules (licenses -> files/licenses, .ico -> icons, ...)
        # behave like a built-in path override.
        override_path = taxonomy_path_for(cfg, local_path)
    remote_cat = override_path if override_path is not None else cat.lower()

    # Get original filename before sanitization (needed for audio track number removal)
    original_basename = os.path.basename(local_path)
    fname = sanitize_filename(original_basename)
    ext = os.path.splitext(fname)[1]
    base_fname = os.path.splitext(fname)[0]
    # Keep original base name (before sanitization) for audio processing
    original_base = os.path.splitext(original_basename)[0]

    # Check if filename is generic (logo.png, artist.jpg, cover.jpg, etc.) and extract info from path
    if cfg.get("use_path_for_generic_names", True) and is_generic_filename(fname):
        image_type = get_image_type(original_basename)
        artist = extract_artist_from_path(local_path)
        
        # Special handling for album covers - include album name
        if image_type == "cover":
            album = extract_album_from_path(local_path)
            if artist and album:
                # Format: "Artist - Album Name.ext"
                artist_clean = sanitize_filename(artist, preserve_spaces=True)
                album_clean = sanitize_filename(album, preserve_spaces=True)
                fname = f"{artist_clean} - {album_clean}{ext}"
            elif artist:
                # Fallback to just artist if no album found
                use_spaced_format = cfg.get("generic_name_spaced_format", True)
                if use_spaced_format:
                    artist_clean = artist.strip()
                    fname = f"{artist_clean} cover{ext}"
                else:
                    artist_clean = sanitize_artist_name(artist)
                    if artist_clean:
                        fname = f"{artist_clean}-cover{ext}"
        elif artist:
            # For logos and artist images
            use_spaced_format = cfg.get("generic_name_spaced_format", True)
            if use_spaced_format:
                # "Artist Name filename.ext" format (with spaces, capitalized)
                artist_clean = artist.strip()
                fname = f"{artist_clean} {base_fname}{ext}"
            else:
                # "artistname-filename.ext" format (compact, lowercase, no spaces)
                artist_clean = sanitize_artist_name(artist)
                if artist_clean:
                    fname = f"{artist_clean}-{base_fname}{ext}"

    # For audio files, handle path-based artist extraction and track number removal
    if cat == "Audio":
        # Try metadata first if enabled
        use_metadata = cfg.get("use_audio_metadata", False)
        artist_from_metadata = None
        title_from_metadata = None
        
        if use_metadata:
            artist_from_metadata, title_from_metadata = facts.metadata
            if artist_from_metadata and title_from_metadata:
                # Create "Artist - Title.ext" format from metadata
                fname = sanitize_filename(f"{artist_from_metadata} - {title_from_metadata}") + ext
        
        # If metadata not available/used, try path-based extraction
        if not (use_metadata and artist_from_metadata and title_from_metadata):
            if cfg.get("use_path_for_audio_names", True):
                artist = extract_artist_from_path(local_path)
                if artist:
                    # Remove track number from original base filename (before sanitization)
                    title_without_track = remove_track_number(original_base)
                    if title_without_track:
                        # Format as "Artist - Title.ext" with proper sanitization
                        # Sanitize artist (preserve spaces) and title (preserve spaces) separately
                        artist_clean = sanitize_filename(artist, preserve_spaces=True)
                        title_clean = sanitize_filename(title_without_track, preserve_spaces=True)
                        # Combine artist and title
                        fname = f"{artist_clean} - {title_clean}{ext}"
                    else:
                        # If no title after removing track number, just use artist
                        fname = sanitize_filename(artist) + ext

    # Optional: strip common garbage patterns (very conservative)
    if cfg.get("clean_filename", True):
        # remove bracket tags like [MacKed], (1080p), etc. but keep extension
        root, ext = os.path.splitext(fname)
        root = re.sub(r"[\[\(].{1,40}?[\]\)]", "", root).strip("-_. ")
        root = re.sub(r"-{2,}", "-", root).strip("-")
        fname = (root or "file") + ext

    # Organize by artist if enabled
    organize_by_artist = cfg.get("organize_by_artist", False)
    artist_name = None
    
    if organize_by_artist:
        # Extract artist name from path
        if cat == "Audio":
            artist_name = extract_artist_from_path(local_path)
        elif cat == "Images":
            # For images, check if they're related to an artist (covers, logos, artist images)
            image_type = get_image_type(original_basename)
            if image_type in ("cover", "logo", "artist"):
                artist_name = extract_artist_from_path(local_path)
    
    # Choose the relative folder once; prefix and custom name join once below.
    if override_path is not None:
        relative = f"{remote_cat}/{fname}" if remote_cat else fname
    elif organize_by_artist and artist_name:
        relative = f"audio/{artist_name}/{fname}"
    elif cat == "Scripts":
        language = get_script_language_subfolder(os.path.splitext(local_path)[1].lower()).lower()
        is_package, package_root, rel_path = facts.package
        if is_package and package_root and rel_path:
            package_name = sanitize_filename(os.path.basename(package_root))
            package_path = "/".join(sanitize_filename(part) for part in rel_path.split(os.sep))
            relative = f"{remote_cat}/{language}/{package_name}/{package_path}"
        else:
            relative = f"{remote_cat}/{language}/{fname}"
    elif cat == "Images" and cfg.get("use_image_subfolders", True) and get_image_type(original_basename):
        folder = {"cover": "covers", "logo": "logos", "artist": "artists"}[get_image_type(original_basename)]
        relative = f"{remote_cat}/{folder}/{fname}"
    else:
        relative = f"{remote_cat}/{fname}"
    if custom_name:
        source_ext = os.path.splitext(local_path)[1]
        final_name = custom_name if os.path.splitext(custom_name)[1] else custom_name + source_ext
        relative = "/".join(part for part in (os.path.dirname(relative), sanitize_filename(final_name, preserve_spaces=True)) if part)
    base = cfg.get("repo_path_prefix", "")
    root = f"{base}/uploads" if base else "uploads"
    return f"{root}/{relative}", cat

