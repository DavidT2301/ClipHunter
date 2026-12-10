"""Optional YouTube upload; no credentials are stored by ClipsHunter."""
import json
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def upload_youtube(path, token, title, description):
    opener = build_opener(NoRedirect())
    length = path.stat().st_size
    headers = {"Authorization": "Bearer " + token}
    metadata = json.dumps({"snippet":{"title":title,"description":description,"categoryId":"22"},
                           "status":{"privacyStatus":"private"}}).encode()
    req = Request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                  data=metadata, headers={**headers,"Content-Type":"application/json",
                    "X-Upload-Content-Length":str(length),"X-Upload-Content-Type":"video/mp4"},method="POST")
    with opener.open(req,timeout=60) as response:
        location = response.headers.get("Location","")
    url = urlsplit(location)
    if url.scheme!="https" or url.netloc!="www.googleapis.com" or url.path!="/upload/youtube/v3/videos":
        raise ValueError("Invalid upload session URL")
    with path.open("rb") as file:
        req = Request(location,data=file,headers={**headers,"Content-Length":str(length),"Content-Type":"video/mp4"},method="PUT")
        with opener.open(req,timeout=120) as response:
            result=json.load(response)
    if not result.get("id"):
        raise ValueError("No video ID returned")
    return result["id"]
