import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "AI_Interview_Platform.settings")
application = get_wsgi_application()
