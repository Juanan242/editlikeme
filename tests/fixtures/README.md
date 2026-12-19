# Test fixtures

Small `.drt` timelines exported from DaVinci Resolve 21.0.2 (free edition, Windows) from a made-up project: two 3-second test-pattern clips (`C:/media/clip01.mkv`, `C:/media/clip02.mkv`) and one tone (`C:/media/audio01.wav`), 60 fps.

| File | Contents |
| --- | --- |
| `base.drt` | V1: clip01, clip02 back to back. A1: their audio. A2: audio01. No transition, title or marker. |
| `transition_title.drt` | The same, plus a Push transition across the cut, a "Black Border" title with the text `Sample title` on V2, and one timeline marker. |

Both are exports as DaVinci wrote them, with two changes so they carry nothing personal:

- The user id stored in `project.xml` is replaced with a made-up one.
- The title's Fusion composition stored a cache path under the exporting user's profile folder. It now points to `C:\media\CacheClip`.

Do not add real media or projects here. The `check_private.py` script allows media and project files only in this folder, so anything you add must be small and made up.
