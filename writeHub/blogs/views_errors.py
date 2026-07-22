from django.shortcuts import render


def forbidden(request, message="You don't have permission to do that."):
    """Render the branded 403 page for permission failures raised manually in views."""
    return render(request, "errors/403.html", {"message": message}, status=403)


def error_400(request, exception=None):
    return render(request, "errors/400.html", status=400)


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
