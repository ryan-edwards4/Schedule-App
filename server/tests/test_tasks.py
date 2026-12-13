def create_task(client, title="Study", estimate_min=50):
    return client.post("/tasks", json={"title": title, "estimate_min": estimate_min})


def test_create_task(client):
    response = create_task(client)

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Study"
    assert body["estimate_min"] == 50
    assert body["status"] == "TODO"
    assert "id" in body
    assert "created_at" in body


def test_list_tasks_in_creation_order(client):
    create_task(client, title="A")
    create_task(client, title="B")

    response = client.get("/tasks")

    assert response.status_code == 200
    # Compare only the last two, in case your local database already has tasks.
    assert [task["title"] for task in response.json()][-2:] == ["A", "B"]


def test_create_rejects_blank_title(client):
    assert create_task(client, title="   ").status_code == 422


def test_create_rejects_estimate_out_of_range(client):
    assert create_task(client, estimate_min=0).status_code == 422
    assert create_task(client, estimate_min=601).status_code == 422


def test_update_changes_only_sent_fields(client):
    task_id = create_task(client).json()["id"]

    response = client.patch(f"/tasks/{task_id}", json={"status": "DONE"})

    assert response.status_code == 200
    assert response.json()["status"] == "DONE"
    assert response.json()["title"] == "Study"


def test_update_missing_task_returns_404(client):
    assert client.patch("/tasks/999999", json={"title": "X"}).status_code == 404


def test_delete_task(client):
    task_id = create_task(client).json()["id"]

    assert client.delete(f"/tasks/{task_id}").status_code == 204
    remaining_ids = [task["id"] for task in client.get("/tasks").json()]
    assert task_id not in remaining_ids


def test_delete_missing_task_returns_404(client):
    assert client.delete("/tasks/999999").status_code == 404


def test_marking_done_sets_completed_at_and_undoing_clears_it(client):
    task_id = create_task(client).json()["id"]
    assert create_task(client).json()["completed_at"] is None

    done = client.patch(f"/tasks/{task_id}", json={"status": "DONE"}).json()
    assert done["completed_at"] is not None

    undone = client.patch(f"/tasks/{task_id}", json={"status": "TODO"}).json()
    assert undone["completed_at"] is None


def test_editing_a_done_task_keeps_its_completed_at(client):
    task_id = create_task(client).json()["id"]
    first = client.patch(f"/tasks/{task_id}", json={"status": "DONE"}).json()["completed_at"]

    again = client.patch(f"/tasks/{task_id}", json={"status": "DONE", "title": "Renamed"})

    assert again.json()["completed_at"] == first
