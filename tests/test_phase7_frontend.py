from django.test import Client
from django.urls import reverse


def test_home_page_renders_and_sets_csrf_cookie() -> None:
    client = Client()
    response = client.get(reverse('home'))

    assert response.status_code == 200
    html = response.content.decode('utf-8')
    assert 'QueryMind' in html
    assert 'chart.umd.min.js' in html
    assert 'css/styles.css' in html
    assert 'js/app.js' in html
    assert 'csrftoken' in response.cookies
