import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_database_status_endpoint() -> None:
    """Verify the DRF database status endpoint connects to PostgreSQL."""
    client = APIClient()
    url = reverse('database-status')
    response = client.get(url)

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data['status'] == 'ok'
    assert data['database_engine'] == 'postgresql'
    assert data['database_connected'] is True
