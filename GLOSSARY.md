# Gupload

Gupload plans and publishes files to a chosen GitHub repository.

## Language

**Source**:
A local file or remote URL selected for upload. A URL remains unresolved until execution downloads it.

**Destination**:
The repository, branch and final remote path or release asset name chosen for a source.

**Offline plan**:
A reviewable description of sources, destinations, naming, collision choices and output formats, created without contacting GitHub or reading credentials.

**Reviewed plan**:
An offline plan saved for review and validated again before execution; changed sources or destinations require a new plan.

**Artist artwork**:
Cover, logo and artist-photo files identified by their image role. Covers include the names cover, artwork and art.

**Collision policy**:
The choice to reuse identical remote content, rename a new upload, or explicitly update an existing destination.
