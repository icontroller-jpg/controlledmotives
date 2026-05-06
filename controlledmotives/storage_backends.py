import boto3
from storages.backends.s3boto3 import S3Boto3Storage
from django.conf import settings


class MediaStorage(S3Boto3Storage):
    bucket_name = settings.AWS_STORAGE_BUCKET_NAME
    file_overwrite = False
    default_acl = None
    querystring_auth = True
    querystring_expire = 3600
    custom_domain = None

    def _save(self, name, content):
        print(f"MediaStorage._save called: {name}")  # ← add this
        return super()._save(name, content)