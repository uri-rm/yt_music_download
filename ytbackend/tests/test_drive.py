from app.backup.drive import GoogleDriveBackupService


class FakeCredentials:
    def __init__(self):
        self.token = "old-token"
        self.expiry = None
        self.refreshed_with = None

    def refresh(self, request):
        self.refreshed_with = request
        self.token = "new-token"


async def test_access_token_refreshes_with_google_request():
    service = GoogleDriveBackupService(
        client_id="client",
        client_secret="secret",
        refresh_token="refresh",
        folder_id="folder",
    )
    credentials = FakeCredentials()
    service._credentials = credentials

    token = await service._access_token(force_refresh=True)

    assert token == "new-token"
    assert credentials.refreshed_with is not None
    assert callable(credentials.refreshed_with)
