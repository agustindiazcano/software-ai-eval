from app import get_secret
def test_secret():
    assert get_secret() == 'super_secret_token'
