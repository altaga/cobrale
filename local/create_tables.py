"""Create local DynamoDB tables for the CoDi Gateway WooCommerce API."""

from __future__ import annotations

import os
import time

import boto3
from botocore.exceptions import ClientError

ENDPOINT = os.environ.get("AWS_ENDPOINT_URL", "http://127.0.0.1:8000")
REGION = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")


def client():
    return boto3.client(
        "dynamodb",
        endpoint_url=ENDPOINT,
        region_name=REGION,
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "local"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "local"),
    )


def wait_ready(c, retries: int = 30) -> None:
    for i in range(retries):
        try:
            c.list_tables()
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError(f"DynamoDB Local not ready at {ENDPOINT}")


def ensure_table(c, **kwargs) -> None:
    name = kwargs["TableName"]
    try:
        c.describe_table(TableName=name)
        print(f"exists: {name}")
        return
    except ClientError:
        pass
    c.create_table(**kwargs)
    print(f"created: {name}")


def main() -> None:
    c = client()
    wait_ready(c)

    ensure_table(
        c,
        TableName="codi-wp-charges",
        AttributeDefinitions=[
            {"AttributeName": "PK", "AttributeType": "S"},
            {"AttributeName": "SK", "AttributeType": "S"},
            {"AttributeName": "numRef", "AttributeType": "S"},
            {"AttributeName": "peyQrId", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "PK", "KeyType": "HASH"},
            {"AttributeName": "SK", "KeyType": "RANGE"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "GSI-NumRef",
                "KeySchema": [
                    {"AttributeName": "numRef", "KeyType": "HASH"},
                    {"AttributeName": "SK", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
            {
                "IndexName": "GSI-PeyQrId",
                "KeySchema": [{"AttributeName": "peyQrId", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            },
        ],
        BillingMode="PAY_PER_REQUEST",
    )

    print("DynamoDB Local tables ready.")


if __name__ == "__main__":
    main()
