from rest_framework import serializers


class StrictTextSerializer(serializers.Serializer):
    """Do not let DRF coerce numeric credential fields into strings."""
    def to_internal_value(self,data):
        if not isinstance(data,dict):
            raise serializers.ValidationError('Expected a credential object.')
        for field in self.fields:
            if field in data and not isinstance(data[field],str):
                raise serializers.ValidationError({field:'Must be text.'})
        return super().to_internal_value(data)


class LoginSerializer(StrictTextSerializer):
    otp = serializers.CharField(required=False, allow_blank=True, max_length=6, trim_whitespace=False)
    username = serializers.CharField(max_length=50)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )


class RefreshSerializer(StrictTextSerializer):
    refresh = serializers.CharField(max_length=8192, trim_whitespace=False)
