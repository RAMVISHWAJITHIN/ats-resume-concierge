# Dependency audit notes

`pip-audit` is run in CI.

As of 2026-12-29, Pillow 13.0.0 is pulled in by ReportLab and has CVE-2026-137940 (medium, availability-only ImageMath crash). Pillow 13.1.0 is the planned fix and was not yet published. This application does not decode untrusted images or call `ImageMath`. CI ignores that single advisory until 13.1.0 is available.

All other previously reported advisories in the lockfile were upgraded to patched versions.
