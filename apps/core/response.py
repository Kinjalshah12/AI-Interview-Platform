"""
Standard API response helpers.

Every endpoint returns the same envelope:

    {
        "success": true | false,
        "status":  <http_status_code>,
        "message": "<human-readable message>",
        "data":    <payload or null>
    }

For list endpoints the payload is automatically wrapped with pagination info:

    "data": {
        "count":    <int>,
        "next":     <url | null>,
        "previous": <url | null>,
        "results":  [...]
    }

Usage
-----
    from apps.core.response import api_response

    # success — single object
    return api_response("Interview created.", data=serializer.data, status_code=201)

    # success — list (plain list, no pagination)
    return api_response("Sessions retrieved.", data=items)

    # success — paginated list (pass the paginated dict from DRF paginator)
    return api_response("Sessions retrieved.", data=paginated_data)

    # error
    return api_response("Not found.", success=False, status_code=404)
"""
from rest_framework import status as drf_status
from rest_framework.response import Response


def api_response(
    message: str,
    data=None,
    success: bool = True,
    status_code: int = drf_status.HTTP_200_OK,
) -> Response:
    """
    Build a standardised Response object.

    Parameters
    ----------
    message     : Human-readable description of the outcome.
    data        : Payload — dict, list, or None.
                  - A list is automatically wrapped as
                    {"count": n, "next": null, "previous": null, "results": [...]}
                  - A dict that already contains a "results" key is left as-is
                    (assumed to be a paginator output).
                  - Any other dict is returned directly under "data".
                  - None → "data": null
    success     : True for 2xx outcomes, False for errors.
    status_code : HTTP status code to set on the response.
    """
    if isinstance(data, list):
        payload = {
            "count": len(data),
            "next": None,
            "previous": None,
            "results": data,
        }
    else:
        payload = data  # dict (paginated or plain) or None

    body = {
        "success": success,
        "status": status_code,
        "message": message,
        "data": payload,
    }

    return Response(body, status=status_code)
