from django.conf import settings
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.deconstruct import deconstructible
from storages.backends.s3boto3 import S3Boto3Storage


def _criar_s3_storage(
    bucket_name,
    location,
    querystring_auth,
    custom_domain=None,
    url_protocol=None,
):
    """Instancia um backend S3Boto3Storage configurável para MinIO (dev) ou AWS S3 (prod)."""
    opcoes = {
        'bucket_name': bucket_name,
        'location': location,
        'default_acl': getattr(settings, 'AWS_DEFAULT_ACL', None),
        'file_overwrite': getattr(settings, 'AWS_S3_FILE_OVERWRITE', False),
        'querystring_auth': querystring_auth,
        'addressing_style': getattr(settings, 'AWS_S3_ADDRESSING_STYLE', 'path'),
        'signature_version': getattr(settings, 'AWS_S3_SIGNATURE_VERSION', 's3v4'),
        'endpoint_url': getattr(settings, 'AWS_S3_ENDPOINT_URL', None),
        'access_key': getattr(settings, 'AWS_ACCESS_KEY_ID', None),
        'secret_key': getattr(settings, 'AWS_SECRET_ACCESS_KEY', None),
        'region_name': getattr(settings, 'AWS_S3_REGION_NAME', 'us-east-1'),
    }
    if custom_domain:
        opcoes['custom_domain'] = custom_domain
    if url_protocol:
        opcoes['url_protocol'] = url_protocol
    return S3Boto3Storage(**opcoes)


@deconstructible
class PublicMediaStorage(S3Boto3Storage):
    """Storage S3-compatível para mídias públicas (ex.: capas de livros)."""

    def __init__(self, **kwargs):
        opcoes = {
            'bucket_name': getattr(settings, 'AWS_STORAGE_BUCKET_NAME', 'arandu-acervo'),
            'location': getattr(settings, 'AWS_PUBLIC_MEDIA_LOCATION', 'public'),
            'default_acl': getattr(settings, 'AWS_DEFAULT_ACL', None),
            'file_overwrite': getattr(settings, 'AWS_S3_FILE_OVERWRITE', False),
            'querystring_auth': False,
            'custom_domain': getattr(settings, 'AWS_S3_PUBLIC_DOMAIN', None),
            'url_protocol': getattr(settings, 'AWS_S3_URL_PROTOCOL', 'http:'),
            'addressing_style': getattr(settings, 'AWS_S3_ADDRESSING_STYLE', 'path'),
            'signature_version': getattr(settings, 'AWS_S3_SIGNATURE_VERSION', 's3v4'),
            'endpoint_url': getattr(settings, 'AWS_S3_ENDPOINT_URL', None),
            'access_key': getattr(settings, 'AWS_ACCESS_KEY_ID', None),
            'secret_key': getattr(settings, 'AWS_SECRET_ACCESS_KEY', None),
            'region_name': getattr(settings, 'AWS_S3_REGION_NAME', 'us-east-1'),
        }
        opcoes.update(kwargs)
        super().__init__(**opcoes)


@deconstructible
class PrivateMediaStorage(Storage):
    """
    Storage privado para arquivos PDF/EPUB do acervo (disco local ou bucket S3/MinIO).

    Os arquivos ficam fora da entrega pública e nunca possuem URL pública direta;
    a entrega ocorre exclusivamente via FileResponse nos endpoints /ler/ e /download/.
    """

    def __init__(self, location=None):
        self._custom_location = location

    @property
    def location(self):
        if self._custom_location is not None:
            return self._custom_location
        return getattr(settings, 'PRIVATE_MEDIA_ROOT', None)

    @location.setter
    def location(self, value):
        if value is None or value == getattr(settings, 'PRIVATE_MEDIA_ROOT', None):
            self._custom_location = None
        else:
            self._custom_location = value

    def get_backend(self):
        if self._custom_location or not getattr(settings, 'USE_S3_STORAGE', False):
            return FileSystemStorage(
                location=self._custom_location or settings.PRIVATE_MEDIA_ROOT,
                base_url=None,
            )

        bucket = (
            getattr(settings, 'AWS_PRIVATE_STORAGE_BUCKET_NAME', None)
            or getattr(settings, 'AWS_STORAGE_BUCKET_NAME', 'arandu-acervo')
        )
        prefix = getattr(settings, 'AWS_PRIVATE_MEDIA_LOCATION', 'private')
        return _criar_s3_storage(
            bucket_name=bucket,
            location=prefix,
            querystring_auth=True,
        )

    def _open(self, name, mode='rb'):
        return self.get_backend()._open(name, mode=mode)

    def _save(self, name, content):
        return self.get_backend()._save(name, content)

    def delete(self, name):
        return self.get_backend().delete(name)

    def exists(self, name):
        return self.get_backend().exists(name)

    def size(self, name):
        return self.get_backend().size(name)

    def listdir(self, path):
        return self.get_backend().listdir(path)

    def get_available_name(self, name, max_length=None):
        return self.get_backend().get_available_name(name, max_length=max_length)

    def get_valid_name(self, name):
        return self.get_backend().get_valid_name(name)

    def path(self, name):
        return self.get_backend().path(name)

    def url(self, name):
        raise ValueError(
            'Arquivos armazenados em PrivateMediaStorage não possuem URL pública direta.'
        )


private_storage = PrivateMediaStorage()
