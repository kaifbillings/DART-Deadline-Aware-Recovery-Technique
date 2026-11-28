# Package status and release contents

Prepared locally for repository review. No commit, push, GitHub Release, DOI or
public archive upload is implied by this package. The project repository is
https://github.com/kaifbillings/DART-Deadline-Aware-Recovery-Technique.

The repository-ready files include frozen protocols and image manifests, the
current source matching the frozen controller digest, the three unchanged
measurement runners, calibration profiles, small decision exports, request-195
evidence, environment provenance, reproduction scripts and tests. The separate
release directory contains a source snapshot ZIP and four raw measurement archives.
`manifest.json` supplies exact raw filenames, sizes and SHA-256 values.

Raw archives are intentionally separate from normal Git history. They retain
original JSON records, plans, logs and timestamps. Machine names and local
network metadata may occur in those historical records. Images, weights,
credentials, `.ssh`, caches, virtual environments and the image-transfer archives
are excluded. No license is invented for the user's code or third-party data.
Choose the repository's intended code/data license before public distribution.

Before publishing:

- Review the prepared source snapshot and existing uncommitted research files.
- Choose the code license and any permissions applicable to measurement records.
- Upload the raw archives as release assets or to an archival host, preserving
  their bytes and checksums. Add the actual permanent URLs after upload.
- Run the raw audit against the downloaded assets and record the result.
- Tag the reviewed source and record its commit in the release description.
- Link the paper and slides to the exact tag/archive version, rather than only
  the repository's moving default branch.

The package does not supply ImageNet image access or a complete historical pip
lock. The Mac setup probe predates the final boundary sessions. Those limitations
remain documented even after the package is made public.
