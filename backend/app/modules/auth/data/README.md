# Common-password list (PRD BR-A1)

`common-passwords.txt.gz` is copied **unchanged** from Django, where `CommonPasswordValidator` uses it for the
same check:

- Source: https://github.com/django/django/blob/main/django/contrib/auth/common-passwords.txt.gz
- Downloaded: 2026-12-24 · 80,228 bytes · SHA-256 `3c1baed62596de36860824eb3f436d5932d37ca8b06e59df78f5a44ec175afe4`
- Content: 19,640 unique passwords, one per line, lowercase. Django's docs describe it as "20,000 common passwords
  created by Royce Williams"; that list is the top 20K of Have I Been Pwned's Pwned Passwords v6, which HIBP
  calls "free and open source for everyone to use" (https://haveibeenpwned.com/Passwords).
- Licence: Django's 3-clause BSD licence, kept beside it in `LICENSE-django.txt` as condition 1 requires.
  Using the file does not mean Django endorses this project (condition 3).

Why this list (BUILD_PLAN 8 pre-check, owner's choice 2026-12-24): the SecLists files have an MIT licence for the
repository but no stated licence for the password data, and the NCSC Top-100k file is no longer published.

Only 1,780 entries are 10 characters or longer, the minimum length (BR-A1); the shorter ones are already refused
by the length rule. The file is kept whole so it stays byte-for-byte the published one.
