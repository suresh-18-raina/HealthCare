"""Create DynamoDB tables with AWS-managed encryption at rest."""
import boto3
from config import Config

TABLES = [
    (Config.DYNAMODB_RECORDS_TABLE, "record_id"),
    (Config.DYNAMODB_QUARANTINE_TABLE, "quarantine_id"),
    (Config.DYNAMODB_USERS_TABLE, "user_id"),
    (Config.DYNAMODB_AUDIT_TABLE, "log_id"),
    (Config.DYNAMODB_RULES_TABLE, "rule_id"),
    (Config.DYNAMODB_REPORTS_TABLE, "report_id"),
]


def create_tables():
    client = boto3.client("dynamodb", region_name=Config.AWS_REGION)
    for table_name, pk in TABLES:
        try:
            client.create_table(
                TableName=table_name,
                KeySchema=[{"AttributeName": pk, "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": pk, "AttributeType": "S"}],
                BillingMode="PAY_PER_REQUEST",
                SSESpecification={"Enabled": True},
            )
            print(f"[CREATED] {table_name} (PK={pk})")
        except client.exceptions.ResourceInUseException:
            print(f"[EXISTS] {table_name}")


if __name__ == "__main__":
    create_tables()
