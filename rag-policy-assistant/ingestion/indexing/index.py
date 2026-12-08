import os
from pathlib import Path

from azure.identity import DefaultAzureCredential
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    VectorSearch,
    VectorSearchProfile,
)
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path.cwd() / ".env")

AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT")
AZURE_SEARCH_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME")

if not AZURE_SEARCH_ENDPOINT:
    raise ValueError("AZURE_SEARCH_ENDPOINT is not set")

if not AZURE_SEARCH_INDEX_NAME:
    raise ValueError("AZURE_SEARCH_INDEX_NAME is not set")

credential = DefaultAzureCredential()

index_client = SearchIndexClient(
    endpoint=AZURE_SEARCH_ENDPOINT,
    credential=credential,
)


def create_search_index() -> SearchIndex:
    fields = [
        SearchField(
            name="chunk_id",
            type=SearchFieldDataType.String,
            key=True,
            searchable=True,
        ),
        SearchField(
            name="document_id",
            type=SearchFieldDataType.String,
            filterable=True,
            searchable=True,
        ),
        SearchField(
            name="document_name",
            type=SearchFieldDataType.String,
            searchable=True,
            filterable=True,
        ),
        SearchField(
            name="content",
            type=SearchFieldDataType.String,
            searchable=True,
        ),
        SearchField(
            name="embedding",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=3072,
            vector_search_profile_name="policy-vector-profile",
        ),
        SearchField(name="page_number", type=SearchFieldDataType.Int32, filterable=True),
        SearchField(name="section", type=SearchFieldDataType.String, searchable=True, filterable=True),
        SearchField(name="department", type=SearchFieldDataType.String, searchable=True, filterable=True),
        SearchField(name="policy_type", type=SearchFieldDataType.String, searchable=True, filterable=True),
        SearchField(name="country", type=SearchFieldDataType.String, searchable=True, filterable=True),
        SearchField(name="employee_type", type=SearchFieldDataType.String, searchable=True, filterable=True),
        SearchField(name="version", type=SearchFieldDataType.String, filterable=True),
        SearchField(name="effective_date", type=SearchFieldDataType.DateTimeOffset, filterable=True),
        SearchField(name="expiration_date", type=SearchFieldDataType.DateTimeOffset, filterable=True),
        SearchField(name="is_current", type=SearchFieldDataType.Boolean, filterable=True),
        SearchField(name="access_level", type=SearchFieldDataType.String, filterable=True),
    ]

    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="policy-hnsw")],
        profiles=[
            VectorSearchProfile(
                name="policy-vector-profile",
                algorithm_configuration_name="policy-hnsw",
            )
        ],
    )

    return SearchIndex(
        name=AZURE_SEARCH_INDEX_NAME,
        fields=fields,
        vector_search=vector_search,
    )


def create_or_update_index() -> SearchIndex:
    index = create_search_index()
    result = index_client.create_or_update_index(index)
    print(f"Search index created/updated: {result.name}")
    return result


if __name__ == "__main__":
    create_or_update_index()
