"""Reading htmx request headers directly (no django-htmx).

A view that returns a partial for htmx must still return a full page for a
history-restore request: htmx asks for the whole page when Back or Forward
misses its local cache. Views that branch on these headers must also vary
on both (``HTMX_VARY_HEADERS``) so a cache never mixes the two responses.
"""

HTMX_VARY_HEADERS = ("HX-Request", "HX-History-Restore-Request")


def wants_partial(request):
    """True for an htmx request that isn't a history restore."""
    return (
        request.headers.get("HX-Request") == "true"
        and request.headers.get("HX-History-Restore-Request") != "true"
    )
