from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect
from django.contrib import messages
from django.views.decorators.http import require_POST

from users.models import Shop
from .services.importer import import_from_yaml_stream
from .services.exceptions import InvalidYamlError, ImportValidationError


@staff_member_required
@require_POST
def run_import_view(request):
    uploaded = request.FILES.get('yaml_file')
    if not uploaded:
        messages.error(request, 'Файл не выбран.')
        return redirect('/admin/products/product/')

    # 1. Суперпользователь выбирает магазин из формы; поставщик — свой автоматически
    if request.user.is_superuser:
        shop_id = request.POST.get('shop_id')
        if not shop_id:
            messages.error(request, 'Выберите магазин для импорта.')
            return redirect('/admin/products/product/')
        shop = Shop.objects.filter(pk=shop_id).first()
    else:
        shop = getattr(request.user, 'shop', None)

    if shop is None:
        messages.error(request, 'Магазин не найден.')
        return redirect('/admin/products/product/')

    # 2. Импорт
    try:
        stats = import_from_yaml_stream(shop.user, uploaded.read())
    except (InvalidYamlError, ImportValidationError) as exc:
        messages.error(request, f'Ошибка данных: {exc}')
    except Exception as exc:
        messages.error(request, f'Импорт упал: {exc}')
    else:
        messages.success(request, f'Импорт завершён: {stats.as_dict()}')
    return redirect('/admin/products/product/')