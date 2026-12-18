SKYNET HOTFIX 1

Fixed startup NameError: theme_tint is now imported from face in app.py.
The function already existed in face.py; app.py used it during avatar/theme initialization without importing it.
No avatar assets, avatar renderer, feature modules, or runtime data were intentionally changed by this hotfix.

Validation: app.py and face.py compile; focused feature test suite passed (28 tests).
