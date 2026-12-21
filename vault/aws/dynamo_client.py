from typing import Any, Dict, List, Optional
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from config import Config


class DynamoDBManager:
    """Clean AWS DynamoDB integration layer using IAM roles (no hardcoded keys)."""

    def __init__(self, region_name: Optional[str] = None):
        self.region_name = region_name or Config.AWS_REGION
        self._resource = None

    @property
    def resource(self):
        if self._resource is None:
            self._resource = boto3.resource("dynamodb", region_name=self.region_name)
        return self._resource

    def health_check(self) -> Dict[str, Any]:
        if Config.STORAGE_MODE != "aws":
            return {
                "mode": "local",
                "status": "local_mode_active",
                "region": self.region_name,
                "message": "Running safely in local mode without AWS credentials.",
            }
        try:
            client = boto3.client("dynamodb", region_name=self.region_name)
            tables = client.list_tables().get("TableNames", [])
            return {
                "mode": "aws",
                "status": "connected",
                "region": self.region_name,
                "tables_found": tables,
            }
        except (BotoCoreError, ClientError) as exc:
            return {
                "mode": "aws",
                "status": "error",
                "region": self.region_name,
                "message": str(exc),
            }

    def put_item(self, table_name: str, item: Dict[str, Any]) -> None:
        table = self.resource.Table(table_name)
        table.put_item(Item=item)

    def scan_items(self, table_name: str) -> List[Dict[str, Any]]:
        table = self.resource.Table(table_name)
        resp = table.scan()
        return resp.get("Items", [])
