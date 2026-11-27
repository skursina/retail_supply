from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models
from django.utils.translation import gettext_lazy as _
from django_rest_passwordreset.tokens import get_token_generator


USER_TYPE_CHOICES = (
    ('shop', 'Магазин'),
    ('buyer', 'Покупатель'),
)

CONTACT_TYPE_CHOICES = (
    ('phone', 'Телефон'),
    ('address', 'Адрес'),
)


class UserManager(BaseUserManager):
    """Менеджер для кастомной модели User (логин по email)."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError('Email обязателен')
        email = self.normalize_email(email)
        # username больше не используется для входа — заполняем его email-ом,
        # чтобы не нарушать unique-constraint.
        extra_fields.setdefault('username', email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        # ВАЖНО: is_active по умолчанию False (подтверждение email),
        # для суперпользователя включаем принудительно.
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Кастомная модель пользователя: логин по email."""

    REQUIRED_FIELDS = []
    USERNAME_FIELD = 'email'

    objects = UserManager()

    email = models.EmailField(_('email address'), unique=True)
    username = models.CharField(
        _('username'),
        max_length=150,
        unique=True, 
        help_text=_('Не более 150 символов. Только лат. буквы, цифры и @/./+/-/_'),
        validators=[UnicodeUsernameValidator()],
        error_messages={'unique': _('Пользователь с таким username уже зарегистрирован.')},
    )
    company = models.CharField(verbose_name='Компания', max_length=40, blank=True)
    position = models.CharField(verbose_name='Должность', max_length=40, blank=True)
    is_active = models.BooleanField(
        _('active'),
        default=False,
        help_text=_('Designates whether this user should be treated as active.'),
    )
    type = models.CharField(
        verbose_name='Тип пользователя',
        choices=USER_TYPE_CHOICES,
        max_length=5,
        default='buyer',
    )

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Список пользователей'
        ordering = ('email',)

    def __str__(self):
        return f'{self.first_name} {self.last_name}'.strip() or self.email


class Shop(models.Model):
    """Магазин/поставщик. Связан 1-к-1 с User типа 'shop'."""

    name = models.CharField(max_length=50, verbose_name='Название')
    url = models.URLField(verbose_name='Ссылка', null=True, blank=True)
    user = models.OneToOneField(
        User,
        verbose_name='Пользователь',
        blank=True,
        null=True,
        on_delete=models.CASCADE,
    )
    state = models.BooleanField(
        verbose_name='Статус получения заказов',
        default=True,
    )

    class Meta:
        verbose_name = 'Магазин'
        verbose_name_plural = 'Список магазинов'
        ordering = ('-name',)

    def __str__(self):
        return self.name


class Contact(models.Model):
    """Контакт пользователя: адрес доставки или телефон."""

    user = models.ForeignKey(
        User,
        verbose_name='Пользователь',
        related_name='contacts',
        on_delete=models.CASCADE,
    )
    type = models.CharField(
        verbose_name='Тип контакта',
        choices=CONTACT_TYPE_CHOICES,
        max_length=10,
        default='address',
    )
    city = models.CharField(max_length=50, verbose_name='Город', blank=True)
    street = models.CharField(max_length=100, verbose_name='Улица', blank=True)
    house = models.CharField(max_length=15, verbose_name='Дом', blank=True)
    structure = models.CharField(max_length=15, verbose_name='Корпус', blank=True)
    building = models.CharField(max_length=15, verbose_name='Строение', blank=True)
    apartment = models.CharField(max_length=15, verbose_name='Квартира', blank=True)
    phone = models.CharField(max_length=20, verbose_name='Телефон', blank=True)

    class Meta:
        verbose_name = 'Контакт пользователя'
        verbose_name_plural = 'Список контактов пользователя'

    def __str__(self):
        if self.type == 'phone':
            return f'Телефон: {self.phone}'
        return f'{self.city} {self.street} {self.house}'.strip()


class ConfirmEmailToken(models.Model):
    """Токен для подтверждения email при регистрации."""
    
    class Meta:
        verbose_name = 'Токен подтверждения Email'
        verbose_name_plural = 'Токены подтверждения Email'

    @staticmethod
    def generate_key():
        return get_token_generator().generate_token()

    user = models.ForeignKey(
        User,
        related_name='confirm_email_tokens',
        on_delete=models.CASCADE,
        verbose_name=_('The User which is associated to this confirm email token'),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_('When was this token generated'),
    )
    key = models.CharField(_('Key'), max_length=64, db_index=True, unique=True)

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = self.generate_key()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'Confirm email token for {self.user}'