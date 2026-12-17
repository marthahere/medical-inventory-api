from datetime import datetime, timedelta, timezone
from app.models import ImportJob
from app.worker import claim_job, run_job

gloves = {"name": "gloves", "unit": "box"}
good_csv = "supply,delta,reason\ngloves,10,delivery\ngloves,-3,used\n"

def upload(client, auth, text):
    return client.post(
        "/imports",
        files={"file": ("stock.csv", text.encode(), "text/csv")},
        headers=auth,
    )

def stock_of(client, auth, supply_id):
    return client.get(f"/supplies/{supply_id}", headers=auth).json()["stock"]

def test_running_a_job_twice_gives_the_same_stock(client, make_user, session_factory):
    auth = make_user()
    sid = client.post("/supplies", json=gloves, headers=auth).json()["id"]
    job_id = upload(client, auth, good_csv).json()["id"]

    run_job(job_id, session_factory)
    assert stock_of(client, auth, sid) == 7
    run_job(job_id, session_factory)
    assert stock_of(client, auth, sid) == 7

def test_bad_row_fails_the_job_and_changes_nothing(client, make_user, session_factory):
    auth = make_user()
    sid = client.post("/supplies", json=gloves, headers=auth).json()["id"]
    text = "supply,delta,reason\ngloves,10,delivery\nmasks,5,delivery\n"
    r = upload(client, auth, text)
    assert r.status_code == 202

    job_id = r.json()["id"]
    run_job(job_id, session_factory)
    job = client.get(f"/imports/{job_id}", headers=auth).json()
    assert job["status"] == "failed"
    assert "row 3" in job["error"]
    assert stock_of(client, auth, sid) == 0

def test_job_the_worker_dropped_gets_picked_up_again(client, make_user, session_factory):
    auth = make_user()
    client.post("/supplies", json=gloves, headers=auth)
    job_id = upload(client, auth, good_csv).json()["id"]

    # a worker takes the job and then "dies" without finishing it
    assert claim_job(session_factory) == job_id
    # the lease is still running and nobody else gets it
    assert claim_job(session_factory) is None

    # pretend a minute went by
    db = session_factory()
    db.get(ImportJob, job_id).locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    db.close()

    assert claim_job(session_factory) == job_id
    run_job(job_id, session_factory)
    job = client.get(f"/imports/{job_id}", headers=auth).json()
    assert job["status"] == "done"
    assert job["attempts"] == 2

def test_cant_see_someone_elses_import(client, make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    client.post("/supplies", json=gloves, headers=a)
    job_id = upload(client, a, good_csv).json()["id"]
    assert client.get(f"/imports/{job_id}", headers=b).status_code == 404
    assert client.get(f"/imports/{job_id}").status_code == 401
