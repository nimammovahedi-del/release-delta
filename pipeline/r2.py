"""Upload to the release-delta-pages R2 bucket with the deploy token
(S3 credentials derive from it: key id = token id, secret = sha256(token))."""
import hashlib, json, os, urllib.request
import boto3
from botocore.config import Config

ACCOUNT = "605419df56f382e24ff5b0e9f69da85f"
BUCKET = "release-delta-pages"


def client():
    tok = os.environ["CLOUDFLARE_API_TOKEN"]
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/user/tokens/verify",
                                 headers={"Authorization": "Bearer " + tok})
    tid = json.loads(urllib.request.urlopen(req, timeout=60).read())["result"]["id"]
    return boto3.client("s3", endpoint_url=f"https://{ACCOUNT}.r2.cloudflarestorage.com", region_name="auto",
                        aws_access_key_id=tid, aws_secret_access_key=hashlib.sha256(tok.encode()).hexdigest(),
                        config=Config(retries={"max_attempts": 6, "mode": "standard"}, max_pool_connections=32))


def put(s3, key, body, ctype="image/webp"):
    s3.put_object(Bucket=BUCKET, Key=key, Body=body, ContentType=ctype,
                  CacheControl="public, max-age=31536000, immutable")
