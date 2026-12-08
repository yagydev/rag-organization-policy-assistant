from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient

from backend.app.core.config import settings

credential = DefaultAzureCredential()

search_client = SearchClient(
    endpoint=settings.azure_search_endpoint,
    index_name=settings.azure_search_index_name,
    credential=credential,
)
