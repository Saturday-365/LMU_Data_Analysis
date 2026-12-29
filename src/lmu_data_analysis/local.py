"""桌面和网页共享本机身份、文件布局及扫描器。"""

from .auto_import import DirectoryImport
from .storage import LocalBlobStore, SQLiteSessionRepository
from .web_service import TelemetryService

LOCAL_DRIVER_ID = 'b9919ff0-6e03-4a15-91dc-68f58ee21516'
LIMIT = 256 * 1024 * 1024


def open_archive(directory, repository=None, blobs=None, limit=LIMIT):
    repository = repository or SQLiteSessionRepository(directory / 'catalog.sqlite3')
    blobs = blobs or LocalBlobStore(directory / 'recordings')
    service = TelemetryService(repository, blobs, directory / 'track-resources')
    return service, DirectoryImport(directory, service, LOCAL_DRIVER_ID, limit)
