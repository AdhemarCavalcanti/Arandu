from django.conf import settings
from django.core.management.base import BaseCommand

from apps.arandu.bucket_init import garantir_bucket_s3


class Command(BaseCommand):
    help = 'Garante a criação do bucket S3/MinIO e a política de acesso (public/* público, private/* privado).'

    def handle(self, *args, **options):
        bucket = getattr(settings, 'AWS_STORAGE_BUCKET_NAME', 'arandu-acervo')
        public_prefix = getattr(settings, 'AWS_PUBLIC_MEDIA_LOCATION', 'public')
        criado = garantir_bucket_s3(
            endpoint_url=getattr(settings, 'AWS_S3_ENDPOINT_URL', None),
            access_key=getattr(settings, 'AWS_ACCESS_KEY_ID', None),
            secret_key=getattr(settings, 'AWS_SECRET_ACCESS_KEY', None),
            bucket_name=bucket,
            public_prefix=public_prefix,
            region_name=getattr(settings, 'AWS_S3_REGION_NAME', 'us-east-1'),
            retries=5,
            delay=1,
        )
        acao = 'criado e configurado' if criado else 'validado e configurado'
        self.stdout.write(
            self.style.SUCCESS(
                f"Bucket '{bucket}' {acao} com sucesso (prefixo público '/{public_prefix}/*')."
            )
        )
