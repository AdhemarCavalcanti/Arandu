import json
import os
import time

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError, EndpointConnectionError


def garantir_bucket_s3(
    endpoint_url,
    access_key,
    secret_key,
    bucket_name,
    public_prefix='public',
    region_name='us-east-1',
    retries=30,
    delay=2,
):
    """
    Garante a existência do bucket S3/MinIO e aplica política pública apenas em `public_prefix/*`.
    Qualquer outro prefixo (como `private/*`) permanece privado para acesso anônimo.
    """
    public_prefix = (public_prefix or 'public').strip('/')
    client = boto3.client(
        's3',
        endpoint_url=endpoint_url or None,
        aws_access_key_id=access_key or None,
        aws_secret_access_key=secret_key or None,
        region_name=region_name or 'us-east-1',
        config=Config(
            signature_version='s3v4',
            s3={'addressing_style': 'path' if endpoint_url else 'auto'},
        ),
    )

    criado = False
    ultimo_erro = None
    for tentativa in range(1, max(1, int(retries)) + 1):
        try:
            try:
                client.head_bucket(Bucket=bucket_name)
            except ClientError as exc:
                codigo = str(exc.response.get('Error', {}).get('Code', ''))
                status_http = exc.response.get('ResponseMetadata', {}).get('HTTPStatusCode')
                if codigo in ('404', 'NoSuchBucket', 'NotFound') or status_http == 404:
                    params = {'Bucket': bucket_name}
                    if not endpoint_url and region_name and region_name != 'us-east-1':
                        params['CreateBucketConfiguration'] = {
                            'LocationConstraint': region_name,
                        }
                    client.create_bucket(**params)
                    criado = True
                else:
                    raise

            politica = {
                'Version': '2012-10-17',
                'Statement': [
                    {
                        'Sid': 'LeituraPublicaCapas',
                        'Effect': 'Allow',
                        'Principal': {'AWS': ['*']},
                        'Action': ['s3:GetObject'],
                        'Resource': [f'arn:aws:s3:::{bucket_name}/{public_prefix}/*'],
                    }
                ],
            }
            client.put_bucket_policy(Bucket=bucket_name, Policy=json.dumps(politica))
            estado = 'criado e configurado' if criado else 'verificado e configurado'
            print(
                f"Bucket '{bucket_name}' {estado} "
                f"(leitura pública somente em '/{public_prefix}/*'; restante privado)."
            )
            return criado
        except (EndpointConnectionError, OSError) as exc:
            ultimo_erro = exc
            if tentativa >= retries:
                raise
            time.sleep(delay)

    if ultimo_erro is not None:
        raise ultimo_erro
    return criado


if __name__ == '__main__':
    garantir_bucket_s3(
        endpoint_url=os.getenv('AWS_S3_ENDPOINT_URL', 'http://minio:9000') or None,
        access_key=os.getenv('AWS_ACCESS_KEY_ID') or os.getenv('MINIO_ROOT_USER'),
        secret_key=os.getenv('AWS_SECRET_ACCESS_KEY') or os.getenv('MINIO_ROOT_PASSWORD'),
        bucket_name=os.getenv('AWS_STORAGE_BUCKET_NAME', 'arandu-acervo'),
        public_prefix=os.getenv('AWS_PUBLIC_MEDIA_LOCATION', 'public'),
        region_name=os.getenv('AWS_S3_REGION_NAME', 'us-east-1'),
    )
