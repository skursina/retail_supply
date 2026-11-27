from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import Contact, User


class UserSerializer(serializers.ModelSerializer):
    """Публичное представление пользователя (без пароля)."""
    class Meta:
        model = User
        fields = ('id', 'email', 'username', 'first_name', 'last_name',
                  'company', 'position', 'type', 'is_active')
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    """Регистрация: только базовые поля."""
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ('email', 'username', 'first_name', 'last_name',
                  'password', 'password_confirm', 'company', 'position', 'type')
        extra_kwargs = {
            'username': {'required': False},
            'first_name': {'required': True},
            'last_name': {'required': True},
        }

    def validate(self, attrs):
        if attrs['password'] != attrs.pop('password_confirm'):
            raise serializers.ValidationError({'password_confirm': 'Пароли не совпадают.'})
        user_type = attrs.get('type', 'buyer')          
        if user_type not in ('buyer', 'shop'):
            raise serializers.ValidationError({'type': "Допустимо: 'buyer' или 'shop'."})
        return attrs

    def create(self, validated_data):
        # username опционален — если не передан, выставим email
        validated_data.setdefault('username', validated_data['email'])
        password = validated_data.pop('password')
        user = User(**validated_data, is_active=False)
        user.set_password(password)
        user.save()
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class ConfirmEmailSerializer(serializers.Serializer):
    token = serializers.CharField()


class ContactSerializer(serializers.ModelSerializer):
    """CRUD контактов с бизнес-правилами: 1 телефон, до 5 адресов."""

    class Meta:
        model = Contact
        fields = ('id', 'type', 'city', 'street', 'house', 'structure',
                  'building', 'apartment', 'phone')
        read_only_fields = ('id',)

    def validate(self, attrs):
        ctype = attrs.get('type', getattr(self.instance, 'type', 'address'))

        if ctype == 'phone':
            if not attrs.get('phone') and not getattr(self.instance, 'phone', ''):
                raise serializers.ValidationError({'phone': 'Телефон обязателен.'})

            if self.instance is None:
                request = self.context.get('request')
                if request and request.user.is_authenticated:
                    if request.user.contacts.filter(type='phone').count() >= 1:
                        raise serializers.ValidationError(
                            {'type': 'У пользователя может быть только один телефон.'})

        elif ctype == 'address':
            required = ('city', 'street', 'house', 'phone')
            for field in required:
                if not attrs.get(field) and not getattr(self.instance, field, ''):
                    raise serializers.ValidationError(
                        {field: 'Обязательное поле для адреса.'})

            if self.instance is None:
                request = self.context.get('request')
                if request and request.user.is_authenticated:
                    if request.user.contacts.filter(type='address').count() >= 5:
                        raise serializers.ValidationError(
                            {'type': 'Максимум 5 адресов доставки.'})
        else:
            raise serializers.ValidationError({'type': 'Неизвестный тип контакта.'})

        return attrs