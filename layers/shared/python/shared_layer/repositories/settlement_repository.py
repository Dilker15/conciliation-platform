import time                                                                      
import boto3
from boto3.dynamodb.types import TypeDeserializer
from shared_layer.models.settlement import Settlement
from shared_layer.services.observability import get_logger                      
import os
from typing import Any

logger = get_logger()                                                            

class SettlementRepository:

    def __init__(self):
        self._client = boto3.client("dynamodb")
        self._table_name = os.environ["CONCILIATION_TABLE_NAME"]
        self._deserializer = TypeDeserializer()

    def create_settlement_batch(self, settlements: list[Settlement]):
        start = time.perf_counter()                                              
        requests = []

        for settlement in settlements:
            requests.append({
                "PutRequest": {
                    "Item": {
                        "PK": {
                            "S": f"FILE#{settlement.file_id}"
                        },
                        "SK":{
                            "S":f"SETTLEMENT#{settlement.settlement_id}"
                        },
                        "transaction_id": {
                            "S": settlement.transaction_id
                        },
                        "provider_name": {
                            "S": settlement.provider_name
                        },
                        "settled_amount": {
                            "N": str(settlement.settled_amount)
                        },
                        "currency": {
                            "S": settlement.currency
                        },
                        "settlement_status": {
                            "S": settlement.settlement_status
                        },
                        "settlement_date": {
                            "S": settlement.settlement_date.isoformat()
                        }
                    }
                }
            })

        response = self._client.batch_write_item(
            RequestItems={
                self._table_name: requests
            }
        )

        unprocessed = response.get("UnprocessedItems", {}).get(self._table_name, [])   
        if unprocessed:                                                                
            logger.error("settlements_unprocessed", extra={                            
                "requested": len(requests),
                "unprocessed": len(unprocessed),
            })
        else:                                                                         
            logger.debug("settlement_batch_written", extra={                           
                "items": len(requests),
                "duration_ms": int((time.perf_counter() - start) * 1000),
            })


    def get_settlements_paginated(self,file_id: str,limit: int = 5000,last_evaluated_key: dict[str, Any] | None = None) -> tuple[list[dict], dict | None]:

        start = time.perf_counter()
        params = {
            "TableName": self._table_name,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :sk)",
            "ExpressionAttributeValues": {
                ":pk": {
                    "S": f"FILE#{file_id}"
                },
                ":sk": {
                    "S": "SETTLEMENT#"
                }
            },
            "Limit": limit
        }

        if last_evaluated_key:
            params["ExclusiveStartKey"] = last_evaluated_key

        response = self._client.query(**params)

        items = [
            {
                key: self._deserializer.deserialize(value)
                for key, value in item.items()
            }
            for item in response.get("Items", [])
        ]

        logger.debug("settlements_page_read", extra={
            "items": len(items),
            "has_more": "LastEvaluatedKey" in response,
            "duration_ms": int((time.perf_counter() - start) * 1000),
        })

        return (
            items,
            response.get("LastEvaluatedKey")
        )
