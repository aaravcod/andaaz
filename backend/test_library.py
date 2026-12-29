"""Private edit, publication and S3 boundary checks on disposable data."""
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from . import storage
from .auth import attempts
from .db import WorkInProgress, connect
from .main import app
from .streaming import as_wav


class LibraryTests(TestCase):
    def setUp(self):
        attempts.clear()
        folder=self.enterContext(TemporaryDirectory())
        self.addCleanup(setattr,app.state,"engine",app.state.engine)
        app.state.engine=connect("sqlite:///"+str(Path(folder)/"test.db"))
        def account(name,role):
            client=self.enterContext(TestClient(app,headers={"X-Andaaza":"1"}))
            client.post("/api/auth/signup",json={"name":name,"email":name+"@example.com",
                "password":"temporary test account","role":role}).raise_for_status()
            return client
        self.elder=account("Elder","elder")
        self.other=account("Other","elder")
        self.learner=account("Learner","learner")
        self.data=as_wav(bytes(32000))
        self.elder.post("/api/elder/sessions",content=self.data,headers={"Content-Type":"audio/wav"}).raise_for_status()
        self.path="/api/elder/sessions/1"
        self.body={"title":"Garden","category":"Gardening","steps":["Water","Wait","Check"],"cues":{"touch":"Sticky"}}

    def test_private_edits(self):
        partial={**self.body,"revision":0,"steps":["Private wording","",""]}
        self.elder.put(self.path+"/edits",json=partial).raise_for_status()
        self.assertEqual(self.other.put(self.path+"/edits",json=partial).status_code,404)
        self.assertEqual(self.other.get("/api/elder/sessions").json(),[])
        self.assertEqual(self.learner.get("/api/search?q=wording").json(),[])
        self.assertEqual(self.elder.get("/api/elder/sessions").json()[0]["edits"]["steps"],partial["steps"])
        self.elder.post(self.path+"/publish",json=self.body).raise_for_status()
        with Session(app.state.engine) as db:
            self.assertIsNone(db.get(WorkInProgress,1))
        path="/api/elder/lessons/5"
        self.assertEqual(self.other.get(path+"/history").status_code,404)
        updated=dict(self.body,version=1,cues={"sound":"Listen"})
        self.assertEqual(self.other.patch(path,json=updated).status_code,404)
        self.elder.patch(path,json=updated).raise_for_status()
        self.assertEqual(self.elder.patch(path,json=updated).status_code,409)
        lesson=self.learner.get("/api/lessons/5").json()
        self.assertNotIn("cues.touch",lesson["trace"])
        self.assertEqual(lesson["trace"]["cues.sound"],{"kind":"edit"})
        self.elder.post(path+"/restore/1",json={"version":2}).raise_for_status()
        self.assertEqual(self.learner.get("/api/lessons/5").json()["cues"],self.body["cues"])

    def test_storage_boundary(self):
        with patch.object(storage,"published",side_effect=lambda data,*args:data) as mirror:
            self.assertEqual(self.elder.get(self.path+"/audio").content,self.data)
            self.assertEqual(self.learner.get(self.path+"/audio").status_code,404)
            mirror.assert_not_called()
            self.elder.post(self.path+"/publish",json=self.body).raise_for_status()
            self.assertEqual(self.learner.get(self.path+"/audio").content,self.data)
            mirror.assert_called_once_with(self.data,"audio/wav")

    def test_s3(self):
        from moto import mock_aws
        with mock_aws(),patch.object(storage,"settings",{"S3_BUCKET":"andaaza-test","AWS_ACCESS_KEY_ID":"testing",
                                                        "AWS_SECRET_ACCESS_KEY":"testing"}):
            storage.client.cache_clear()
            self.addCleanup(storage.client.cache_clear)
            client=storage.client()
            client.create_bucket(Bucket="andaaza-test")
            self.assertEqual(storage.published(self.data),self.data)
            rows=client.list_objects_v2(Bucket="andaaza-test")["Contents"]
            self.assertEqual(len(rows),1)
            self.assertEqual(storage.published(self.data),self.data)
            client.put_object(Bucket="andaaza-test",Key=rows[0]["Key"],Body=b"wrong")
            self.assertEqual(storage.published(self.data),self.data)
