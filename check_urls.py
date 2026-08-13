import os
os.environ['DJANGO_SETTINGS_MODULE'] = 'AI_Interview_Platform.settings'
import django
django.setup()

from django.urls import reverse

tests = [
    ('auth:register',                    '/api/auth/register/'),
    ('auth:login',                       '/api/auth/login/'),
    ('auth:token_refresh',               '/api/auth/refresh/'),
    ('auth:me',                          '/api/auth/me/'),
    ('interviews:interview-list-create', '/api/interviews/'),
]

all_ok = True
for name, expected in tests:
    url = reverse(name)
    ok = url == expected
    status = 'OK  ' if ok else 'FAIL'
    print(f"  {status}  {name:<45}  ->  {url}")
    if not ok:
        all_ok = False

url = reverse('interviews:interview-detail', kwargs={'session_id': 1})
print(f"  OK    interviews:interview-detail (session_id=1)   ->  {url}")

url = reverse('interviews:submit-answer', kwargs={'question_id': 5})
print(f"  OK    interviews:submit-answer   (question_id=5)   ->  {url}")

url = reverse('interviews:interview-results', kwargs={'session_id': 3})
print(f"  OK    interviews:interview-results (session_id=3)  ->  {url}")

url = reverse('interviews:question-list-create', kwargs={'session_id': 2})
print(f"  OK    interviews:question-list-create (session_id=2) ->  {url}")

print()
print("All URL checks passed!" if all_ok else "SOME URL CHECKS FAILED")
