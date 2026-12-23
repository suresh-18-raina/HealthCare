import os
import boto3
from botocore.exceptions import ClientError

REGION = os.environ.get("AWS_REGION", "ap-south-1")
PREFIX = os.environ.get("DYNAMODB_TABLE_PREFIX", "hc_vault")

TABLE_KEYS = {
    f"{PREFIX}_persons": "person_uid",
    f"{PREFIX}_settings": "setting_key",
    f"{PREFIX}_users": "item_id",
    f"{PREFIX}_rules": "item_id",
    f"{PREFIX}_records": "item_id",
    f"{PREFIX}_quarantine": "item_id",
    f"{PREFIX}_datasets": "item_id",
    f"{PREFIX}_audit_logs": "item_id",
    f"{PREFIX}_reports": "item_id",
}


def main():
    ddb = boto3.client("dynamodb", region_name=REGION)
    for table_name, pk in TABLE_KEYS.items():
        try:
            ddb.describe_table(TableName=table_name)
            print(f"[SKIP] Already exists: {table_name}")
            continue
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ResourceNotFoundException":
                raise

        print(f"[CREATE] {table_name} (PK={pk}) ...")
        ddb.create_table(
            TableName=table_name,
            KeySchema=[{"AttributeName": pk, "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": pk, "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        waiter = ddb.get_waiter("table_exists")
        waiter.wait(TableName=table_name)
        print(f"[ACTIVE] {table_name}")


if __name__ == "__main__":
    main()