from django.conf import settings


class NoCacheMiddleware:
    """Prevent browser and BFCache caching of dynamic responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        static_url = getattr(settings, "STATIC_URL", "/static/")
        media_url = getattr(settings, "MEDIA_URL", "/media/")
        path = request.path_info

        if (static_url and path.startswith(f"/{static_url.lstrip('/')}")) or (
            media_url and path.startswith(f"/{media_url.lstrip('/')}")
        ):
            return response

        response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0, private"
        response["Pragma"] = "no-cache"
        response["Expires"] = "0"
        return response
