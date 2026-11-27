from django.shortcuts import render


def index(request):
    """
    Отдаёт SPA-страницу с минимальным фронтендом.
    Все данные — через /api/ (REST).
    """
    return render(request, 'index.html')