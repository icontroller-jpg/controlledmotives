"""
cleanup.py
Run with: venv/Scripts/python.exe manage.py shell < cleanup.py
Deletes all objects under artworks/ in your B2 bucket.
"""

import boto3
import django
from django.conf import settings

b2 = boto3.client(
    "s3",
    endpoint_url=settings.AWS_S3_ENDPOINT_URL,
    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    region_name=settings.AWS_S3_REGION_NAME,
)

bucket    = settings.AWS_STORAGE_BUCKET_NAME
paginator = b2.get_paginator('list_objects_v2')
total     = 0

for page in paginator.paginate(Bucket=bucket, Prefix='artworks/'):
    objects = page.get('Contents', [])
    if not objects:
        continue
    b2.delete_objects(
        Bucket=bucket,
        Delete={'Objects': [{'Key': o['Key']} for o in objects]}
    )
    total += len(objects)
    print(f"Deleted {len(objects)} objects...")

print(f"Done — {total} objects removed from {bucket}/artworks/")