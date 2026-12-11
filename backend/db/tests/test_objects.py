"""S3ObjectStore's signed links. boto3 signs locally, so these need no server."""

from urllib.parse import parse_qs, urlparse

from gameplay_db.objects import S3ObjectStore


def store(**kw):
    return S3ObjectStore("bucket", "http://s3:9000", "key", "secret", **kw)


def test_signed_links_point_at_the_address_the_browser_reaches():
    """Inside Docker Compose the API reaches storage at http://s3:9000, which a browser cannot open."""
    url = urlparse(store(public_endpoint_url="http://127.0.0.1:9000").presigned_get("videos/v1/source.mp4", 300))
    assert (url.scheme, url.netloc, url.path) == ("http", "127.0.0.1:9000", "/bucket/videos/v1/source.mp4")
    assert parse_qs(url.query)["X-Amz-Expires"] == ["300"]


def test_without_a_public_address_links_use_the_store_s_own():
    assert urlparse(store().presigned_get("k", 60)).netloc == "s3:9000"


def test_an_upload_link_is_a_signed_put_for_that_key():
    url = store(public_endpoint_url="http://127.0.0.1:9000").presigned_put("videos/v1/source.mp4", 3600)
    q = parse_qs(urlparse(url).query)
    assert urlparse(url).path == "/bucket/videos/v1/source.mp4" and q["X-Amz-Expires"] == ["3600"]
