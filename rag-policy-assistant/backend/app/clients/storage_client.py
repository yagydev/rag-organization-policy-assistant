from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient

from backend.app.core.config import settings

credential = DefaultAzureCredential()

blob_service_client = BlobServiceClient(
    account_url=getattr(settings, "azure_storage_account_url", ""),
    credential=credential,
)
